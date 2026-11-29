# Roslyn: usages, data exchanges, and keeping a solution current

Research for ticket `calm-poc-1ub0.1` (map `calm-poc-1ub0`). Planning input only; no product code.

## Sources and how to read the citations

- **`R:`** = `dotnet/roslyn` at commit `16f9bd284cd49604ac82998bfe778a8eb16d4347`. That is the exact commit the
  `Microsoft.CodeAnalysis.*` **5.3.0** packages referenced by `tools/roslyn-analyzer/calm-roslyn-analyzer.csproj`
  were built from (the `<repository commit=…>` element of the package `.nuspec` in the local NuGet cache).
  `R:path#L10` expands to `https://github.com/dotnet/roslyn/blob/16f9bd284cd49604ac82998bfe778a8eb16d4347/path#L10`.
  Doc comments in these files are the same text Microsoft Learn's API reference is generated from.
- **Learn** = Microsoft Learn pages, linked in full.
- **Probe** = an observation, not a documented guarantee. I ran a throwaway console program (same four package
  versions as the repo helper, .NET SDK 8.0.424, macOS arm64) against a scratch two-project solution under `/tmp`.
  It is not part of the repository and was not committed. Probe results are labelled so they are never mistaken
  for a documented contract. The scratch sample is described in "Probe sample" at the end.
- **PR #41** = `tools/roslyn-analyzer/Program.cs` as changed by GitHub PR #41, function `RepositoryGraph` and its
  helpers (`ContainingType`, `StableId`, `CanonicalName`, `DependencyKind`, `IsInRepository`).

---

## Direct answers

### 1. Enumerating every class, interface and record with a stable identity

**Reliable way: walk declared symbols, not syntax.** For each project, take `Compilation.Assembly.GlobalNamespace`
and recurse through `GetNamespaceMembers()` / `GetTypeMembers()` (nested types via `INamedTypeSymbol.GetTypeMembers()`),
or call `Compilation.GetSymbolsWithName(_ => true, SymbolFilter.Type)`, which is documented to "return source
declaration symbols" (`R:src/Compilers/Core/Portable/Compilation/Compilation.cs#L3780-L3783`).

- Use `Compilation.Assembly.GlobalNamespace`, **not** `Compilation.GlobalNamespace`: the latter is "all namespaces and
  types defined in source code or in referenced metadata, merged into a single namespace hierarchy"
  (`R:src/Compilers/Core/Portable/Compilation/Compilation.cs#L938-L942`), i.e. it includes the framework and every
  referenced project.
- Participant filter: `TypeKind.Class` or `TypeKind.Interface`; records are classes with `ITypeSymbol.IsRecord == true`
  (`R:src/Compilers/Core/Portable/Symbols/ITypeSymbol.cs#L141`). Exclude `TypeKind.Struct` (this also drops
  `record struct`, whose `IsRecord` is also true — Probe: `Money` reported `Struct+record`), `Enum`, `Delegate`.
  `TypeKind` also has `Error`, `Submission`, `Module` and, in this Roslyn version, `Extension`
  (`R:src/Compilers/Core/Portable/Symbols/TypeKind.cs#L18-L93`); an allow-list of `Class`/`Interface` is safer than a
  deny-list.
- **Partial**: one symbol per type regardless of how many parts. `ISymbol.Locations` / `DeclaringSyntaxReferences`
  list every part: "partial types such as classes, structs, and interfaces … may be defined in more than one location"
  (`R:src/Compilers/Core/Portable/Symbols/ISymbol.cs#L166-L200`). Probe: `Outer<T>` split over two files and three
  declarations came back once with `DeclaringSyntaxReferences.Length == 3`.
- **Nested / generic**: both are plain `INamedTypeSymbol`s; arity is `INamedTypeSymbol.Arity`, the uninstantiated
  declaration is `OriginalDefinition` ("the original symbol, as it was defined in source or metadata",
  `R:src/Compilers/Core/Portable/Symbols/ISymbol.cs#L214-L219`).

**Stable identity.** Symbol objects are *not* stable: they belong to one `Compilation`, and a new compilation is made
on every edit (Probe: `SymbolEqualityComparer.Default.Equals` on `Service` from the pre-edit and post-edit
compilations returned `false`). A string key is required. Options, in order of fitness:

| Key | Public? | What it distinguishes | Documented gaps |
| --- | --- | --- | --- |
| `ISymbol.GetDocumentationCommentId()` / `DocumentationCommentId.CreateDeclarationId(symbol)` on `OriginalDefinition` | yes (`R:src/Compilers/Core/Portable/Symbols/ISymbol.cs#L225-L229`, `R:src/Compilers/Core/Portable/DocumentationCommentId.cs#L44-L50`) | namespace, nesting, generic arity (`` T:Ns.Outer`1.Inner`1 `` vs `T:Ns.Outer`), per the ID-string rules on Learn (<https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/xmldoc/#id-strings>) | Has **no assembly component** (same full name in two projects collides). **File-local types collide** (Probe: two `file class Hidden` in different files of one project both gave `T:Shop.Domain.Hidden`). Return type is nullable — "null if the symbol doesn't support documentation comments". Round-trips with `DocumentationCommentId.GetSymbolsForDeclarationId(id, compilation)` (`R:src/Compilers/Core/Portable/DocumentationCommentId.cs#L98`). |
| Assembly name + namespace + chain of `ISymbol.MetadataName` | yes (`R:src/Compilers/Core/Portable/Symbols/ISymbol.cs#L58`) | everything above **and** file-local types (Probe: `MetadataName` was `<Part2>F27A…__Hidden` vs `<Part3>F490…__Hidden`) | The file-local metadata name embeds a hash derived from the file, so the key changes if the file is moved/renamed (inferred from the probe output; I did not read the name-mangling source). Round-trips with `Compilation.GetTypeByMetadataName`, which returns null on ambiguity (`R:src/Compilers/Core/Portable/Compilation/Compilation.cs#L1195-L1207`). |
| `SymbolKey` | **no — `internal`** (`R:src/Workspaces/SharedUtilitiesAndExtensions/Compiler/Core/SymbolKey/SymbolKey.cs#L113`) | Designed for exactly this ("resolve the 'same' symbol across compilations", `#L19-L23`) | Not callable from outside Roslyn; format is versioned and explicitly not stable across Roslyn versions (`#L115-L121`). |
| `ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat)` (what PR #41 hashes) | yes | namespace and nesting | Encodes type-**parameter names and type arguments**, not arity: `Outer<T>` for the definition, `IRepo<Shop.Domain.Order>` for a use (Probe). No assembly, no file-local distinction. A display format, not an identity. |

Recommendation the evidence supports: key = `(assembly name, documentation-comment id of OriginalDefinition)`, with a
decision still needed for file-local types (see Open questions). Namespace for rule selection is
`symbol.ContainingNamespace.ToDisplayString()` — global-namespace types need a defined representation.

**Multi-targeting multiplies participants.** `MSBuildWorkspace` creates one `Project` per target framework and
suffixes the project name with `(tfm)` (`R:src/Workspaces/MSBuild/BuildHost/MSBuild/ProjectFile/ProjectFile.cs#L56-L87`,
`R:src/Workspaces/MSBuild/Core/MSBuild/MSBuildProjectLoader.Worker.cs#L267-L275`). Probe: changing one project to
`net8.0;net6.0` turned 2 projects into 3, with two compilations both named `Lib` and every type enumerated twice with
the same assembly name and doc id. De-duplication (or choosing one TFM) is a decision, not something Roslyn does.

### 2. Establishing static references and the participants that cross a call

No single approach covers every fact. The reliable split is **declared symbols for declaration-level facts,
`IOperation` for body-level facts**; a bare syntax walk is reliable for none of them on its own.

| Fact | Reliable source | Exact API | Why the others fall short |
| --- | --- | --- | --- |
| Inheritance | declared symbol | `INamedTypeSymbol.BaseType` ("the declared base type", `R:src/Compilers/Core/Portable/Symbols/ITypeSymbol.cs#L27-L31`) | `GetOperation` returns `null` on base-list syntax (Probe). Syntax walk: see PR #41 defects 1–2. |
| Implementation | declared symbol | `ITypeSymbol.Interfaces` — directly implemented only, "does not include interfaces that are base interfaces of directly implemented interfaces" (`#L33-L38`); `AllInterfaces` is the transitive set (`#L40-L51`) | same |
| Field / property type | declared symbol | `IFieldSymbol.Type`, `IPropertySymbol.Type` on `GetMembers()` | `GetOperation` is `null` for field and property declarations (Probe). Compiler-generated backing fields appear as members with `IsImplicitlyDeclared == true` (Probe: `<Last>k__BackingField`, primary-constructor capture `<repo>P`) and must be skipped or they double-count. |
| Parameter / return type (signature) | declared symbol | `IMethodSymbol.Parameters[i].Type`, `IMethodSymbol.ReturnType` (`R:src/Compilers/Core/Portable/Symbols/IMethodSymbol.cs#L97-L131`); generic constraints via `ITypeParameterSymbol.ConstraintTypes` (`R:src/Compilers/Core/Portable/Symbols/ITypeParameterSymbol.cs#L82-L85`) | `GetOperation` is `null` for `ParameterSyntax` and `TypeConstraintSyntax` (Probe). |
| Call | `IOperation` | `IInvocationOperation.TargetMethod` → `.ContainingType` (`R:src/Compilers/Core/Portable/Operations/OperationInterfaces.xml#L699-L731`) | Syntax needs `InvocationExpressionSyntax` + `GetSymbolInfo` and still misses calls with no invocation syntax: collection-initializer `Add` calls are `IInvocationOperation`s (`#L707-L714`), base-constructor calls, delegate `Invoke`. |
| Construction | `IOperation` | `IObjectCreationOperation.Constructor` / `.Type` (`#L1214-L1244`) | One operation covers `new T(...)` **and** target-typed `new(...)` (Probe: both L9 `new()` and L20 `new(7, c)` produced `ObjectCreation` with syntax kind `ImplicitObjectCreationExpression`). A walk over `ObjectCreationExpressionSyntax` alone misses the latter. Attribute applications also surface as an `IObjectCreationOperation` under `IAttributeOperation` (`#L3630-L3645`). |
| Participants crossing a call (data exchange) | `IOperation` + symbols | Per `IInvocationOperation` / `IObjectCreationOperation`: `Arguments[i].Parameter.Type` (declared parameter type), `Arguments[i].Value.Type` (static type actually passed), `TargetMethod.ReturnType` (`#L750-L757`, `#L2313-L2340`) | Arguments are bound to parameters by the compiler, "in evaluation order", with "default values … supplied for optional arguments missing in source" and params collected into arrays (`#L750-L756`). Syntax cannot pair named/optional/params arguments with parameters without re-implementing overload resolution. |
| Method-group / delegate use | `IOperation` | `IMethodReferenceOperation.Method` ("a reference to a method other than as the target of an invocation", `#L890-L906`), `IDelegateCreationOperation` (`#L1865-L1881`) | — |
| Member access | `IOperation` | `IFieldReferenceOperation`, `IPropertyReferenceOperation`, `IEventReferenceOperation` (all `IMemberReferenceOperation`) | — |
| `typeof`, casts, patterns, locals | `IOperation` | `ITypeOfOperation.TypeOperand` (`#L1897-L1912`), `IConversionOperation.Type`, `IPatternOperation.NarrowedType`, `IVariableDeclaratorOperation.Symbol.Type` | — |

Points that hold across the table:

- **Decomposing a type into participants is always needed.** A `Type` is frequently not a participant itself:
  `List<Order>`, `Outer<Customer>.Inner<Order>[]`, `Customer?`, `Task<IRepo<Order>>`. Walk
  `IArrayTypeSymbol.ElementType`, `INamedTypeSymbol.TypeArguments` (including those of each `ContainingType`), and
  compare on `OriginalDefinition`. Probe: decomposing the field type `Outer<Customer>.Inner<Order>[]` this way
  yielded `` Outer`1.Inner`1 ``, `Order`, `Customer`. Whether `List<Order>` as a parameter counts as "`Order` crosses
  the call" is a definition question for ticket `.9`, not something Roslyn settles.
- **`IOperation` reports the static target, as bound.** For `repo.Save(o)` with `repo : IRepo<Order>` the target is
  `IRepo<Order>.Save` (Probe) — the interface, never the implementing class. `IInvocationOperation.IsVirtual` says
  whether dispatch is virtual (`#L745-L748`). This matches the map's "static, compiler-established" definition.
- **Extension methods**: Probe showed `c.Promote()` as `TargetMethod.ContainingType == Ext`, `Instance == null`, and
  the receiver appearing as argument 0. So the usage edge points at the static class that declares the extension,
  and the receiver type shows up as a crossing parameter.
- **Delegate calls**: `f(c)` with `f : OrderFactory` is an `IInvocationOperation` on `OrderFactory.Invoke` (Probe).
  The method the delegate was built from is only visible at the `IMethodReferenceOperation`; the two are not linked
  by Roslyn. Delegates are excluded as participants, so the call edge would be dropped unless a rule says otherwise.
- **Getting operations**: `SemanticModel.GetOperation(node)` is documented only for "the expression or statement
  syntax node" (`R:src/Compilers/Core/Portable/Compilation/SemanticModel.cs#L70-L76`). Probe: it returns a root
  operation for method/accessor/constructor declarations (`MethodBodyOperation`, `ConstructorBodyOperation`), for
  field/property initializers (`FieldInitializer` on the `EqualsValueClause`), for attributes (`Attribute`), and for
  a primary-constructor class declaration (`ConstructorBodyOperation` on the `ClassDeclaration`, containing the base
  constructor `Invocation`); it returns `null` for type declarations without a primary constructor, base lists,
  parameters, field and property declarations, and type constraints. Walk each root with `OperationWalker`
  (`R:src/Compilers/Core/Portable/Operations/OperationWalker.cs`) or `Descendants()`.
- **Dynamic and invalid code are explicit, not silent**: dynamically bound calls are `IDynamicInvocationOperation`
  with no `TargetMethod` (`#L1779-L1800`); code that failed to bind is `IInvalidOperation` (`#L28-L40`).
- **Attribution to the source participant**: `SemanticModel.GetEnclosingSymbol(position)`
  (`R:src/Compilers/Core/Portable/Compilation/SemanticModel.cs#L778`) then `ContainingType`, or simply the type whose
  member body is being walked. Lambdas and local functions sit inside the member's operation tree, so walking by
  member attributes them correctly.
- **`SymbolFinder.FindReferencesAsync` / `FindCallersAsync`** (`R:src/Workspaces/Core/Portable/FindSymbols/SymbolFinder_FindReferences_Legacy.cs#L25`,
  `R:src/Workspaces/Core/Portable/FindSymbols/SymbolFinder_Callers.cs#L23`) answer the inverse question (who refers
  to X) one symbol at a time. They are the wrong shape for building a whole graph; I did not measure them.

#### Where PR #41 is wrong or incomplete

Its walk is `root.DescendantNodes().Where(n => n is IdentifierNameSyntax or ObjectCreationExpressionSyntax or BaseTypeSyntax)`
with `model.GetSymbolInfo(syntax).Symbol ?? model.GetTypeInfo(syntax).Type`. Running that exact expression on the
probe sample:

1. **`BaseTypeSyntax` resolves to nothing for ordinary base lists.** For `class OrderRepo : IRepo<Order>` the
   `SimpleBaseType` node gave a null symbol and null type (Probe), so no `inherits` edge is produced from it. The only
   `inherits` edge in the sample came from a `PrimaryConstructorBaseTypeSyntax` (`: Base(Customer.Anonymous())`),
   where `GetSymbolInfo` returns the base *constructor*. The base class otherwise appears only through the inner
   `IdentifierNameSyntax` and is labelled `field`.
2. **Generic names are never visited.** `IRepo<Order>` is a `GenericNameSyntax`, not an `IdentifierNameSyntax`.
   The sample produced **no edge at all** from `OrderRepo` or `Service` to `IRepo<T>` for the base list, the
   primary-constructor parameter, or the field type — only to the type argument `Order`. `IRepo` is reached solely
   through member-access identifiers (`Save`, `Get`), see 3.
3. **Constructed generics get a dangling destination id.** `repo.Save(o)` binds to `IRepo<Order>.Save`; the edge
   destination is its `ContainingType`, the *constructed* `IRepo<Shop.Domain.Order>`. `StableId` hashes
   `FullyQualifiedFormat`, which prints type arguments, so the id differs from the node id made from the declaration
   (`IRepo<T>`). The destination is checked only with `IsInRepository`, never against `nodes`, so the edge points at
   an id no node has. `OriginalDefinition` is never used.
4. **Implementation is not a kind.** `DependencyKind` returns `inherits` for any `BaseTypeSyntax`; it never consults
   `TypeKind.Interface` or `Interfaces`.
5. **Calls are not a kind.** Every method, property and field reference falls through to `"field"`; the four kinds
   are `constructs`, `inherits`, `parameter`, `field`. There is no call, return-type or property-type kind, and no
   data-exchange information of any sort.
6. **Target-typed `new()` is missed as construction.** `ImplicitObjectCreationExpressionSyntax` is not an
   `ObjectCreationExpressionSyntax`. In the sample, `Order o = new(7, c)` and `List<Order> _orders = new()` produced
   no `constructs` edge.
7. **`var` creates an edge labelled `field`.** `var` is an `IdentifierNameSyntax` whose type info is the inferred
   type; `var viaVar = repo.Get(1)` yielded `Service → Order` kind `field` (Probe).
8. **`parameter` only matches non-generic, non-array, non-nullable, non-qualified parameter types**
   (`id.Parent is ParameterSyntax`). `IRepo<Order> repo`, `Order[] xs`, `Order? o`, `Domain.Order o` all miss it.
9. **Edge creation depends on traversal order.** An edge is kept only if `nodes.ContainsKey(StableId(source))`, but
   `nodes` is filled tree by tree. Whether order can actually drop an edge I did not test; it is a latent coupling.
10. **Node enumeration is by syntax** (`BaseTypeDeclarationSyntax`), so delegates are never nodes (the ticket's
    "misses delegates") while structs and enums are. For this effort delegates/structs/enums are out anyway, but the
    filter must be explicit.
11. **`StableId`** = hash of assembly name + `FullyQualifiedFormat`. Besides defect 3, it changes if a type parameter
    is renamed (`Outer<T>` → `Outer<TItem>`) and collides for file-local types of the same name.
12. **"Completeness" is not completeness.** It is `complete` when `workspace.Diagnostics` has no `Failure` and every
    project yields a compilation. Compilation errors are never inspected. Probe: a project with an unrestored
    `PackageReference` loaded with **zero** workspace diagnostics while its compilation had an error for the
    unresolved package namespace — PR #41 would report `complete`.
13. **Multi-targeted projects** are walked once per TFM. Nodes and edges merge by id (same assembly name), and edge
    locations are de-duplicated at the end, but each node's `Locations` list is appended once per TFM pass with no
    de-duplication, and `Project` records only the first TFM's project name (see answer 1).
14. **One-shot only**: a new `MSBuildWorkspace` and full load per invocation; nothing incremental.

What PR #41 does get right and is worth keeping: it uses the semantic model rather than names; it restricts both ends
to symbols declared in repository source via `Locations.Any(IsInSource)`; it merges partial declarations by id; it
orders output deterministically.

### 3. Keeping a loaded solution current; behaviour while the code does not compile

**Mechanism.** `Solution` is an immutable snapshot; edits produce a new snapshot
(Learn: <https://learn.microsoft.com/en-us/dotnet/csharp/roslyn-sdk/work-with-workspace> — "you can modify solutions
by constructing new instances based on existing solutions and specific changes").

- **Text change**: `Solution.WithDocumentText(DocumentId, SourceText, PreservationMode)` — "creates a new solution
  instance with the document specified updated to have the text specified"
  (`R:src/Workspaces/Core/Portable/Workspace/Solution/Solution.cs#L1285-L1290`). Look the document up with
  `Solution.GetDocumentIdsWithFilePath(path)` (`#L1734`), which returns **several** ids when a file is linked into
  more than one project or the project is multi-targeted.
- **File added / removed**: `Solution.AddDocument(...)` (`#L978-L1074`), `Solution.RemoveDocument(DocumentId)` (`#L1178`).
- **Recompilation**: call `Project.GetCompilationAsync()` on the new snapshot (`R:src/Workspaces/Core/Portable/Workspace/Solution/Project.cs#L516-L525`).
  Internally the pending change is replayed onto the previous compilation as
  `Compilation.ReplaceSyntaxTree(oldTree, newTree)` (`R:src/Workspaces/Core/Portable/Workspace/Solution/SolutionCompilationState.TranslationAction_Actions.cs#L31-L45`),
  which "reuses metadata from old compilation object" (`R:src/Compilers/Core/Portable/Compilation/Compilation.cs#L617-L624`).
  Parsing can itself be incremental: `SyntaxTree.WithChangedText` does "an incremental parse … reusing most of the
  current syntax tree" for a minor change (`R:src/Compilers/Core/Portable/Syntax/SyntaxTree.cs#L165-L172`).
- **What is reused (Probe, one-line edit in `Lib.cs`)**: `WithDocumentText` ≈ 6 ms; new compilations for both
  projects ≈ 21 ms; re-binding everything via `GetDiagnostics()` ≈ 9 ms — against ≈ 2.5–4.2 s for a cold one-shot
  process on the same sample. In the edited project 3 of 4 syntax trees and 163 of 163 metadata references were the
  identical objects; in the dependent project all 3 trees and 163 of 164 references were identical (the one replaced
  reference is the edited project).
- **What is *not* reused**: symbols and semantic models. Every snapshot has new `Compilation` objects, so anything
  cached must be keyed by the string identity from answer 1, never by `ISymbol`.
- **Scoping the recomputation.** Roslyn tells you what changed, not which graph edges changed:
  - `Solution.GetChanges(oldSolution)` → `ProjectChanges.GetChangedDocuments()/GetAddedDocuments()/GetRemovedDocuments()` (`Solution.cs#L1714`, `Project.cs#L534-L545`). Probe: reported exactly `Lib.cs`.
  - `Solution.GetProjectDependencyGraph().GetProjectsThatTransitivelyDependOnThisProject(id)` (`R:src/Workspaces/Core/Portable/Workspace/Solution/ProjectDependencyGraph.cs#L315-L318`). Probe: `App` for `Lib`.
  - `Project.GetDependentSemanticVersionAsync()` — "changes whenever the consumable declarations of this project
    and/or projects it depends on change" (`Project.cs#L564-L569`). Probe: adding a public field changed it for both
    projects; a body-only edit changed it for neither. **But** the dependent project still received a new
    `Compilation` object after the body-only edit, so object identity is not a usable "unchanged" signal; the
    version stamp is.
  - Consequence: an edit to file F can change edges *originating* in any file that refers to a declaration in F
    (a renamed method, a changed base type). Re-walking only F is sound only when the semantic version is unchanged.

**`MSBuildWorkspace` does not track the disk and should not be the thing you "apply" edits to.**

- It has no file watcher: there is no `FileSystemWatcher` (or any watcher type) anywhere under
  `src/Workspaces/MSBuild` at this commit (searched), and the Probe confirmed it — after rewriting `Lib.cs` on disk
  and waiting 1.5 s, no workspace event fired, `CurrentSolution` was the same object, and the document text was the
  old text. The only events seen were `SolutionCleared` and `SolutionAdded` during `OpenSolutionAsync`.
  The Learn description of a workspace "firing events when the host environment changes" describes IDE-hosted
  workspaces; with `MSBuildWorkspace` the host is you.
- `Workspace.TryApplyChanges(newSolution)` on `MSBuildWorkspace` **writes to disk**: `ApplyDocumentTextChanged` calls
  `SaveDocumentText`, which opens a `StreamWriter(fullPath, append: false)` and overwrites the file
  (`R:src/Workspaces/MSBuild/Core/MSBuild/MSBuildWorkspace.cs#L387-L402`, `#L489-L503`); added/removed documents edit
  the `.csproj` and each call spins up a build-host process (`#L286-L328`). For a daemon mirroring files the agent
  already wrote, that is the wrong direction. Hold the current `Solution` in your own variable and fork it with
  `WithDocumentText`; nothing requires applying it back.
- Workspace change events exist (`Workspace.RegisterWorkspaceChangedHandler`, `R:src/Workspaces/Core/Portable/Workspace/Workspace_Events.cs#L33-L37`;
  the `WorkspaceChanged` event is marked `[Obsolete]` in this version, `R:src/Workspaces/Core/Portable/Workspace/Workspace_EventsLegacy.cs#L24-L25`)
  but only fire when something mutates the workspace — which, per the above, nothing will.
- **Project-level changes are not incremental.** New/removed `.cs` files under SDK-style globbing, `.csproj`,
  `Directory.Build.props`, package restore, and target-framework changes alter the MSBuild evaluation.
  `MSBuildWorkspace` exposes no "reload this project" API (public surface: `OpenSolutionAsync`, `OpenProjectAsync`,
  `CloseSolution`, `R:src/Workspaces/MSBuild/Core/MSBuild/MSBuildWorkspace.cs#L151-L240`); `OpenSolutionAsync` begins
  with `ClearSolution()` (`#L204`). A new `.cs` file can be mirrored by hand with `Solution.AddDocument`, but whether
  MSBuild would actually include it is only known by re-evaluating the project.

**While the code does not compile.** Roslyn is built to answer anyway; nothing throws and nothing is withheld.

- Syntax: "Even when the source text contains syntax errors, a full syntax tree that is round-trippable to the source
  is exposed" (`R:docs/wiki/Roslyn-Overview.md#L171`).
- `Project.GetCompilationAsync()` returns null only when the project's language has no compilation support
  (`Project.cs#L519-L523`); errors are data: `Compilation.GetDiagnostics()` (`Compilation.cs#L1788`).
- Unresolved types become `IErrorTypeSymbol` (`TypeKind.Error`): "used when the compiler cannot determine a symbol
  object to return because of an error" (`R:src/Compilers/Core/Portable/Symbols/IErrorTypeSymbol.cs#L11-L20`).
- Failed binding: `SymbolInfo.Symbol` is null and `CandidateSymbols` / `CandidateReason` carry "best guesses"
  (`R:src/Compilers/Core/Portable/Compilation/SymbolInfo.cs#L24-L46`; reasons such as `OverloadResolutionFailure`,
  `Inaccessible` in `R:src/Compilers/Core/Portable/Compilation/CandidateReason.cs#L9-L104`).
- Probe, one file with seven errors (missing `;`, unbalanced `(`, wrong arity, wrong argument type, unknown name,
  unknown type):
  - every declared type was still enumerated; statements not touched by an error bound exactly as before;
  - `base.Make(;` (syntax error only) still produced a normal `Invocation` bound to `Base.Make()`;
  - `repo.Save(o, 1)` and `Helper.Touch(o)` → `IInvalidOperation`, **no `TargetMethod`**, but `GetSymbolInfo` gave
    the single candidate with `OverloadResolutionFailure`, and the child operations still had their types
    (`Order`, `int`);
  - `new Ghost(c)` → `IInvalidOperation` whose `Type` is an error type named `Ghost`; `Missing.Call(c)` →
    `IInvalidOperation`, no candidates.
- So a graph built during a broken state is **degraded, not absent**: edges whose syntax is intact survive; edges
  through a broken expression vanish unless candidates are deliberately accepted; error-typed targets match no
  participant. A naive diff would report those as *removed usages*. Per-document error counts
  (`SemanticModel.GetDiagnostics()`) and `IInvalidOperation`/`TypeKind.Error` sightings are the available signals
  for "this part of the graph is not trustworthy right now".
- **A load problem can look like broken code.** See PR #41 defect 12: an unrestored package produced no workspace
  diagnostic, only compilation errors and error types. `Project.HasSuccessfullyLoadedAsync` exists but is
  `internal` ("TODO: make this public", `Project.cs#L527-L532`).

### 4. Hosting: one-shot CLI per change versus a long-lived process

**What a cold load consists of** (source-established):

1. `MSBuildLocator.RegisterDefaults()` — must run before any MSBuild type is touched (Learn:
   <https://learn.microsoft.com/en-us/visualstudio/msbuild/find-and-use-msbuild-versions>); the .NET build of the
   locator only finds .NET SDK installs.
2. `OpenSolutionAsync` creates a `BuildHostProcessManager` (`R:src/Workspaces/MSBuild/Core/MSBuild/MSBuildProjectLoader.cs`,
   `LoadSolutionInfoAsync`), which **starts a separate `dotnet` process** running
   `Microsoft.CodeAnalysis.Workspaces.MSBuild.BuildHost.dll` with `--roll-forward LatestMajor`
   (`R:src/Workspaces/MSBuild/Core/MSBuild/BuildHostProcessManager.cs#L231-L256`).
3. For **every project (× every target framework)** the build host evaluates the project and runs a design-time
   build of the `Compile` and `CoreCompile` targets with `DesignTimeBuild=true`, `BuildProjectReferences=false`,
   `SkipCompilerExecution=true`, `ProvideCommandLineArgs=true`
   (`R:src/Workspaces/MSBuild/BuildHost/Build/ProjectBuildManager.cs#L28-L49`, `#L274-L283`). The compiler is not run;
   MSBuild is used to obtain the compiler command line (sources, references, options).
4. Analyzer/source-generator references from that command line are attached to the project
   (`R:src/Workspaces/MSBuild/Core/MSBuild/MSBuildProjectLoader.Worker.cs#L357-L426`) and generators run when a
   compilation is requested (`R:src/Workspaces/Core/Portable/Workspace/Solution/SolutionCompilationState.RegularCompilationTracker_Generators.cs#L300-L312`).
5. `GetCompilationAsync` per project: read and parse every document, load metadata for every reference (the trivial
   probe projects had 163 framework references each). Binding of bodies happens lazily when semantic models or
   operations are requested.

So cold cost scales with **number of projects × target frameworks** (MSBuild evaluation + design-time build each),
then number of source files (parse) and amount of code walked (bind), plus fixed costs: two process starts, JIT,
framework metadata. It also depends on the environment being build-ready: SDK resolvable, packages restored.

**Measured (Probe; tiny sample, so this is a floor, not a forecast):** 2 projects / 7 files: whole one-shot process
2.5 s and 4.2 s wall on two consecutive runs; inside it `OpenSolutionAsync` 0.7–2.5 s, compilations 0.5–1.1 s,
binding everything 0.2–0.8 s. The same edit applied to an already-loaded solution cost ≈ 36 ms end to end
(6 + 21 + 9). I have **no measurement on a realistically sized solution**.

**Comparison.**

| | One-shot CLI per change | Long-lived process |
| --- | --- | --- |
| Per-change cost | Full cold load every time (seconds at minimum; grows with project count) | `WithDocumentText` + rebind of affected projects (tens of ms on the sample) |
| State | None; simplest to reason about; always matches disk | Holds `Solution` + all compilations in memory; must be told about every file change, and must notice project-file/restore changes and reload |
| Staleness risk | None | Real: `MSBuildWorkspace` never notices disk changes itself |
| Memory | Released at exit | Retained; not measured |
| Fits today's helper | Yes — `tools/roslyn-analyzer/Program.cs:116-117` opens a fresh workspace and project per invocation and then builds a brand-new compilation with `CSharpCompilation.Create` (`:141-149`) | Needs a protocol (stdin/stdout or socket) between the Go daemon and the helper, and lifecycle management |

Other hosting facts that bear on the decision:

- **Loading has side effects in the working tree.** Probe: opening a solution whose projects had no `obj/` left
  `obj/` and `bin/` directories behind in each project. A graph builder that runs against a user's checkout creates
  those if absent.
- The repo helper targets `net8.0` with Roslyn 5.3.0 and the only SDK present is 8.0.424; the build host rolled
  forward and the load worked (Probe). Building the probe emitted CS9057 (the package's bundled analyzers reference a
  newer compiler than SDK 8's), a warning only.
- `MSBuildWorkspace.LoadMetadataForReferencedProjects` (`MSBuildWorkspace.cs#L115-L120`) loads referenced projects
  from their built DLLs instead of source — cheaper, but those projects then have no source symbols, so it is
  unsuitable when the graph must span them.
- `MSBuildWorkspace.Diagnostics` (`#L104-L107`) and the `msbuildLogger` / `IProgress<ProjectLoadProgress>` overloads
  of `OpenSolutionAsync` (`#L183-L197`) are the supported ways to observe load problems and per-project load time.

---

## Supporting detail

### Probe sample

Two SDK-style `net8.0` projects, `Lib` (namespace `Shop.Domain`) and `App` (namespace `Shop.App`, references `Lib`).
`Lib` declared: generic interface `IRepo<T>`; `record Order(int Id, Customer Buyer)`; class `Customer`;
`record struct Money`; enum `Status`; delegate `OrderFactory`; `partial class Outer<T>` in three parts over two files
with nested `Inner<U>`; non-generic `Outer`; an attribute class; a static class with an extension method; a base class
with a constructor and a virtual method; a `file class Hidden`. `App` declared `OrderRepo : IRepo<Order>`; a
primary-constructor class `Service(IRepo<Order> repo) : Base(Customer.Anonymous())` carrying an attribute with
`typeof`, an auto-property, a field of type `Outer<Customer>.Inner<Order>[]`, and a method exercising target-typed
`new`, `var`, an extension call, an interface call, a method-group-to-delegate conversion, a lambda, a boxing
conversion, a property pattern, LINQ, a `with` expression, a static call and a delegate invocation; plus a generic
method with a class constraint and a static helper class.

Variants: (a) `Lib` multi-targeted `net8.0;net6.0` with a second `file class Hidden`; (b) `obj/` deleted and an
unrestored `PackageReference` added to `Lib`; (c) one `App` file rewritten with seven deliberate errors.

### Facts from the semantic layer worth knowing when designing the extractor

- `Compilation`, `SyntaxTree` and `Solution` are immutable and thread-safe snapshots (`R:docs/wiki/Roslyn-Overview.md#L101`,
  `#L193`, `#L234`), so a graph can be computed from a snapshot while newer edits are queued.
- `GetSymbolInfo` on a `new C(...)` type name returns the constructor, not the type
  (`R:src/Compilers/CSharp/Portable/Compilation/CSharpSemanticModel.cs#L517-L520`) — one reason raw
  `GetSymbolInfo` over identifiers gives uneven results.
- `IOperation.IsImplicit` marks compiler-generated operations (`R:src/Compilers/Core/Portable/Operations/IOperation.cs#L67-L70`).
  In the probe the delegate creations and many conversions were implicit; the attribute's `ObjectCreation` was
  implicit. Filtering implicit operations would lose real usages.
- `IOperation` is `[InternalImplementationOnly]` and "we reserve the right to change it" (`IOperation.cs#L15-L19`):
  consume it, do not implement it; new operation kinds appear as C# evolves, so a walker must tolerate unknown kinds.
- `IArgumentOperation.Parameter` "can be null for __arglist parameters"
  (`R:src/Compilers/Core/Portable/Operations/OperationInterfaces.xml#L2331-L2334`).
- The local helper today rebuilds a compilation from scratch around one replaced file
  (`tools/roslyn-analyzer/Program.cs:141-149`); `Compilation.ReplaceSyntaxTree` or `Solution.WithDocumentText` is the
  purpose-built equivalent and reuses bound metadata.

---

## Could not verify

- **Cost at realistic scale.** All timings and reuse counts come from a 2-project, 7-file sample. No cold-load,
  incremental or memory figure for a real solution was measured.
- **Memory footprint** of a long-lived process holding a solution: not measured, and I found no documented figure.
- **Source generators under `MSBuildWorkspace`**: the code path that attaches analyzer references and runs
  generators is cited, but I did not run a project that uses a generator, so whether generated types appear as
  participants (and how their identity/locations look) is unconfirmed.
- **File-local type metadata names**: observed only; I did not read the mangling source, so "changes when the file
  is renamed or moved" is an inference from the name's shape.
- **PR #41 defect 9** (order dependence dropping edges) is read from the code, not reproduced.
- **`SymbolFinder` performance** for whole-graph use: not measured.
- **Windows / .NET Framework projects**: the build-host selection logic differs by project kind and OS
  (`BuildHostProcessManager.cs`, `GetKindForProject`); only SDK-style projects on macOS were exercised.
- The absence of a file watcher is established by a search of `src/Workspaces/MSBuild` at the pinned commit plus one
  runtime observation; no documentation page states it as a contract.

## Open questions this raised

1. **Identity of file-local types.** The documentation-comment id collides; the metadata name is unique but tied to
   the file. Are `file`-scoped classes participants at all, and if so, keyed how?
2. **Multi-targeted projects.** One participant per (assembly, type), or per (assembly, TFM, type)? Which TFM's
   compilation is authoritative when `#if` makes them differ?
3. **Does a participant inside a generic or array cross a call?** (`Task<Order>`, `List<Order>`, `Order[]`,
   `Order?`.) Roslyn gives the full type; the unwrapping rule is ours. Same question for field/property types.
4. **Which end of an extension-method or interface call is the usage target?** Roslyn reports the declaring static
   class and the interface respectively, never the receiver's class or the implementation.
5. **Delegate-mediated calls.** Delegates are not participants; is `f(c)` therefore no usage, and is the
   method-group reference (`f = Build`) a usage of the method's containing type?
6. **Graph semantics while the code is broken.** Freeze the last good graph, mark affected participants as
   unknown, or accept `CandidateSymbols`? Removing edges because binding failed would produce false "usage removed"
   and could hide a violation.
7. **Load-health gate.** Since an unrestored project yields no workspace diagnostic, what makes the daemon decide a
   load is trustworthy — an error-count threshold, a required prior `dotnet restore`, a check for error-typed
   references?
8. **Change detection ownership.** Something outside Roslyn must feed file changes in and must detect
   project-file/props/restore changes that require a reload. Is that the Go daemon's existing watcher?
9. **Tolerance for `obj/`/`bin/` creation** in the user's checkout by the design-time build.
10. **Generated code** (source generators, `obj/` files, `*.g.cs`): participants or not?
11. **Scope of an incremental re-walk.** Re-walk the edited file only when `GetDependentSemanticVersionAsync` is
    unchanged and every dependent project otherwise — or maintain a reverse index from declarations to referring
    files?
