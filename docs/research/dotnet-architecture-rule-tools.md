# How existing .NET tools express architecture rules

Research for ticket `calm-poc-1ub0.2` (map `calm-poc-1ub0`). Planning input only; presents options, picks no design.

Sources are each tool's own repository or documentation site. GitHub links are pinned to the commit read on 2026-11-29:

| Tool | Repository / site | Commit read |
|---|---|---|
| NetArchTest | `BenMorris/NetArchTest` (`master`) | `a761f63` |
| ArchUnitNET | `TNG/ArchUnitNET` (`main`) | `2e44945` |
| BannedApiAnalyzers | `dotnet/roslyn` (`main`) | `e164690` |
| CA1506 docs | `dotnet/docs` (`main`) | `7cad2b7` |
| NDepend | `www.ndepend.com/docs`, `www.ndepend.com/default-rules`, `ndepend/NDepend.MCP.Server` (`main`) | `98f5e21` (MCP repo); docs site unversioned |

Short names used below:

- NAT = `https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e`
- AUN = `https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f`
- ROS = `https://github.com/dotnet/roslyn/blob/e164690274becbc5c503382ad1897efc21012bf2/src/RoslynAnalyzers/Microsoft.CodeAnalysis.BannedApiAnalyzers`
- NDMCP = `https://github.com/ndepend/NDepend.MCP.Server/blob/98f5e21b36bb99dca7a06594578faee163093acb/NDepend.Mcp.Tools/Tools/CodeQuery`

---

## 1. Direct answers

### Q1. How does a rule select a group of types?

| Tool | Namespace | Name | Attribute | Inheritance / interface | Kind (class / interface) | Other |
|---|---|---|---|---|---|---|
| **NetArchTest** | `ResideInNamespace(name)` is a case-insensitive **prefix match on the type's full name**; `ResideInNamespaceMatching(regex)`, `…StartingWith`, `…EndingWith`, `…Containing` are regex over the namespace. No glob syntax. | `HaveName`, `HaveNameMatching(regex)`, `HaveNameStartingWith/EndingWith` | `HaveCustomAttribute(Type)`, `HaveCustomAttributeOrInherit` | `Inherit(Type)`, `ImplementInterface(Type)` | `AreClasses()`, `AreInterfaces()`, `AreAbstract()`, `AreSealed()`… | Selection by what a type depends on (`HaveDependencyOn…` as a predicate); `MeetCustomRule(ICustomRule)`; `And()` / `Or()` |
| **ArchUnitNET** | `ResideInNamespace(fullName)` is **exact**; `ResideInNamespaceOrBelow(fullName)` adds children; `ResideInNamespaceMatching(pattern)` is a regex. Slices use their own pattern syntax (`App.(*)`, `(**)`, `..`). PlantUML rules bind a component to a namespace regex via a stereotype (`<<Model.*>>`). | `HaveName…`, `HaveFullName…` with `Containing/StartingWith/EndingWith/Matching` | `HaveAnyAttributes(…)`, `DoNotHaveAnyAttributes(…)` | `AreAssignableTo(…)`, `ImplementInterface(…)` | Entry points `Types()`, `Classes()`, `Interfaces()`, `Attributes()`, `MethodMembers()`… | `ResideInAssembly`; a selection can be named (`.As("Example Layer")`) and reused as an operand of another rule; selection by dependency (`DependOnAny`, `OnlyDependOn` as predicates) |
| **NDepend / CQLinq** | Any C# expression. Helpers: `Application.Namespaces.WithNameLike(regex)`, `WithNameWildcardMatch("*UI*")`, `WithFullNameWildcardMatch("System.I*")`, then `.ChildTypes()` | `t.Name`, `FullName`, `SimpleName`, `NameLike(regex)`, `WithNameIn(…)` | `t.HasAttribute("…")` | `t.Implement("System.IDisposable")`, `BaseClass`, `DerivedTypes` | `t.IsClass`, `t.IsInterface`, `IsAbstract` | Arbitrary LINQ over the code model, including metrics and "who uses what" (`UsingAny`); predefined domains `Application`, `ThirdParty`, `JustMyCode` |
| **BannedApiAnalyzers** | The **target** (what is banned) is one exact symbol per line, as a documentation-comment ID: `T:` type, `M:` method, `P:`, `F:`, `E:`, or `N:` namespace. No wildcard or pattern. The **source** (who is forbidden to use it) is not expressible in the rule: it is "every project whose build includes this `BannedSymbols.txt`". | – | – | – | – | Scope of source is chosen by which `.csproj` lists the file under `<AdditionalFiles>` |

Citations: NetArchTest `ResideInNamespace` prefix match — [NAT/src/NetArchTest.Rules/FunctionDelegates.cs#L250-L256](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/FunctionDelegates.cs#L250-L256); regex variants — [FunctionDelegates.cs#L261-L267](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/FunctionDelegates.cs#L261-L267), [Predicates.cs#L534-L635](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/Predicates.cs#L534-L635); other predicates — [Predicates.cs](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/Predicates.cs) (`HaveCustomAttribute` L198, `Inherit` L242, `ImplementInterface` L264, `AreClasses` L305, `AreInterfaces` L345, `HaveDependencyOn` L644, `MeetCustomRule` L732). ArchUnitNET namespace semantics — [AUN/ArchUnitNET/Domain/Extensions/TypeExtensions.cs#L242-L260](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Domain/Extensions/TypeExtensions.cs#L242-L260); predicate list — [IAddTypePredicate.cs](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Fluent/Syntax/Elements/Types/IAddTypePredicate.cs), [IAddObjectPredicate.cs](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Fluent/Syntax/Elements/IAddObjectPredicate.cs); entry points — [ArchRuleDefinition.cs#L13-L75](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Fluent/ArchRuleDefinition.cs#L13-L75); slice pattern syntax and PlantUML stereotypes — [AUN/documentation/docs/guide.md#L177-L200, L263-L301](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/documentation/docs/guide.md). NDepend name matching and domains — <https://www.ndepend.com/docs/cqlinq-syntax> (sections "Predefined domains", "Matching code elements by name string", "Defining query targets"). BannedApi entry format — [ROS/BannedApiAnalyzers.Help.md](https://github.com/dotnet/roslyn/blob/e164690274becbc5c503382ad1897efc21012bf2/src/RoslynAnalyzers/Microsoft.CodeAnalysis.BannedApiAnalyzers/BannedApiAnalyzers.Help.md).

### Q2. What can it assert?

| Assertion | NetArchTest | ArchUnitNET | NDepend / CQLinq | BannedApiAnalyzers |
|---|---|---|---|---|
| Must not depend on | `ShouldNot().HaveDependencyOn(ns)`, `…OnAny`, `…OnAll` — target named by **string** (namespace or type full name, matched by namespace-segment prefix) | `Should().NotDependOnAny(<selection>)` — target is another selection | `warnif count > 0 from t in A.UsingAny(B) …` | Yes, for exact symbols/namespaces, for the whole project |
| May only depend on | `Should().OnlyHaveDependenciesOn(…)`; inverse `HaveDependenciesOtherThan(…)` | `Should().OnlyDependOn(<selection>)` | Expressible (`t.TypesUsed.Except(allowed).Any()`) | No |
| Only through an interface | No built-in. Composable only partly (see §3.2) | No built-in. Composable: forbidden target = `Classes()` (not `Interfaces()`) in the namespace | No built-in. Composable: filter the used set with `!IsInterface` | No |
| Method-level (calls) | No (type-level only) | `NotCallAny(MethodMembers()…)` | `MethodsCalled`, `IsUsing` on methods/fields | Yes: `M:`, `P:`, `F:`, `E:` entries |
| Cycles | None found in `src/` at the commit read | `Slices().Matching("Module.(*)").Should().BeFreeOfCycles()`; `NotDependOnEachOther()` | Default rules `ND1400 Avoid namespaces mutually dependent`, `ND1401 Avoid namespaces dependency cycles` | No |
| Allowed-edges diagram | No | `Types().Should().AdhereToPlantUmlDiagram(file)` | Dependency graph/matrix UI generates queries | No |
| Counts / thresholds | None as a rule construct. A rule yields pass/fail + failing types | None as a rule construct (`Exist()` / `NotExist()` only) | **Both**: trend metric = reported fact; `warnif count > N` / quality gate `failif value > N` = threshold | None. (Separate analyzer CA1506 thresholds per-symbol class coupling.) |
| Non-dependency assertions | naming, sealed, abstract, visibility, namespace residence, attribute, immutability | naming, visibility, residence, attributes, assignability | anything computable in LINQ | – |
| Baseline of existing violations | No | `FreezingArchRule` (violation store, JSON/XML) | Baseline + "since baseline" queries | `#pragma` / `.editorconfig` severity |

Citations: NetArchTest dependency conditions — [Conditions.cs#L627-L706](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/Conditions.cs#L627-L706); string targets matched through a namespace tree where `"System"` "takes over its descendants" — [NamespaceTree.cs#L10-L32](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/Dependencies/DataStructures/NamespaceTree.cs#L10-L32); only/any/all search modes — [DependencySearch.cs#L12-L65](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/Dependencies/DependencySearch.cs#L12-L65). ArchUnitNET conditions — [IAddObjectCondition.cs](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Fluent/Syntax/Elements/IAddObjectCondition.cs) (`Exist` L16, `DependOnAny` L26, `OnlyDependOn` L38-L44, `NotDependOnAny` L112); slices — [SlicesShould.cs#L48-L54, L150](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Fluent/Slices/SlicesShould.cs#L48-L54) (Tarjan SCC); PlantUML — guide.md L263-L316; freezing — [Freeze/FreezingArchRule.cs](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Fluent/Freeze/FreezingArchRule.cs) and guide.md L223. NDepend — <https://www.ndepend.com/docs/cqlinq-syntax> ("CQLinq code rules"), <https://www.ndepend.com/docs/quality-gates>, <https://www.ndepend.com/docs/trend-monitoring>, default rules at <https://www.ndepend.com/default-rules/NDepend-Rules-Explorer.html> (ND1400, ND1401, ND1403). BannedApi namespace banning — [ROS/Core/SymbolIsBannedAnalyzerBase.cs#L340-L362](https://github.com/dotnet/roslyn/blob/e164690274becbc5c503382ad1897efc21012bf2/src/RoslynAnalyzers/Microsoft.CodeAnalysis.BannedApiAnalyzers/Core/SymbolIsBannedAnalyzerBase.cs#L340-L362). CA1506 — <https://github.com/dotnet/docs/blob/7cad2b7d7050c393cea215d7adcd0746cc7d6cd0/docs/fundamentals/code-analysis/quality-rules/ca1506.md>.

### Q3. Where do rules live, and how is a violation reported?

| Tool | Rules live in | Input analysed | Violation report |
|---|---|---|---|
| **NetArchTest** | C# unit-test code (fluent API), any test framework. Optional grouping into a named `Policy` with per-rule name + description. | Compiled assemblies via Mono.Cecil (`Types.InAssembly`, `InCurrentDomain`, `FromPath`, `FromFile`) | A value, not an exception: `TestResult.IsSuccessful` plus `FailingTypes` / `FailingTypeNames`. The test author asserts on it. **Granularity: the offending source type only** — the result does not name which target it depended on. `PolicyResults.HasViolations` + per-rule results for custom reporting. |
| **ArchUnitNET** | C# unit-test code (fluent API), or a PlantUML component-diagram file referenced from test code | Compiled assemblies ("analyzing C# bytecode"); Debug build recommended | `rule.Check(architecture)` throws `FailedArchRuleException` (test fails); message = rule description (auto-generated from the fluent chain, plus `.Because("…")`) then one line per failing object. Without a framework extension: `rule.HasNoViolations(architecture)` returns bool. |
| **NDepend** | CQLinq text: stored in the NDepend project file, in shareable `.ndrules` XML files, or (per NDepend docs) in C#/VB source. Name, description, how-to-fix, per-issue explanation template are comment tags inside the query. | NDepend's own code model (assemblies + source) | A rule's matches are *issues* (rows with arbitrary extra columns, e.g. *which* DB types a UI type used) with severity/debt; shown in IDE, HTML report. Quality gates give PASS/WARN/FAIL; `NDepend.Console.exe` returns non-zero when a gate fails. A rule flagged *critical* fails the build through the default gate "Critical Rules Violated". |
| **BannedApiAnalyzers** | Plain-text config `BannedSymbols.txt` / `BannedSymbols.*.txt`, one symbol per line with optional `;message`, included per project as `<AdditionalFiles>` | Source, in the compiler (Roslyn semantic model), per edit in the IDE and per build | Compiler diagnostic **RS0030** "The symbol '{0}' is banned in this project{1}" at the **exact usage location** (file/line/span), default severity Warning; severity is changed/escalated through standard analyzer configuration |

Citations: NetArchTest — [README](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/README.md) ("Writing rules", "Grouping rules into Policies", Mono.Cecil dependency), [TestResult.cs#L23-L44](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/TestResult.cs#L23-L44), [Types.cs](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/src/NetArchTest.Rules/Types.cs) (L44-L200), [samples/…/ExamplePolicies.cs#L83-L101](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/samples/NetArchTest.SampleRules/ExamplePolicies.cs#L83-L101). ArchUnitNET — [README](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/README.md), guide.md L245-L262, [ArchUnitNET.xUnit/FailedArchRuleException.cs](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET.xUnit/FailedArchRuleException.cs), [EvaluationResultExtensions.cs#L10-L31](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/ArchUnitNET/Fluent/Extensions/EvaluationResultExtensions.cs#L10-L31). NDepend — <https://www.ndepend.com/docs/ndepend-rule-file>, <https://www.ndepend.com/docs/cqlinq-syntax> ("Defining Description and HowToFix texts", "Defining Issues Explanation Pattern"), <https://www.ndepend.com/docs/quality-gates>, <https://www.ndepend.com/docs/critical-cqlinq-rule>. BannedApi — Help.md; descriptor [ROS/Core/SymbolIsBannedAnalyzer.cs#L21-L30](https://github.com/dotnet/roslyn/blob/e164690274becbc5c503382ad1897efc21012bf2/src/RoslynAnalyzers/Microsoft.CodeAnalysis.BannedApiAnalyzers/Core/SymbolIsBannedAnalyzer.cs#L21-L30); message text [ROS/Core/BannedApiAnalyzerResources.resx#L132-L134](https://github.com/dotnet/roslyn/blob/e164690274becbc5c503382ad1897efc21012bf2/src/RoslynAnalyzers/Microsoft.CodeAnalysis.BannedApiAnalyzers/Core/BannedApiAnalyzerResources.resx#L132-L134); ID [ROS/Core/AnalyzerReleases.Shipped.md#L7](https://github.com/dotnet/roslyn/blob/e164690274becbc5c503382ad1897efc21012bf2/src/RoslynAnalyzers/Microsoft.CodeAnalysis.BannedApiAnalyzers/Core/AnalyzerReleases.Shipped.md).

### Q4. Smallest rule vocabulary covering the four proofs

Three primitives are enough; the surveyed tools all reduce to them:

1. **Selector** — a set of Participants picked by **namespace pattern** and, optionally, **kind** (`class` / `interface` / `record`).
2. **Forbidden-edge assertion** — "no Usage may go from selector *A* to selector *B*".
3. **Measure** — a count over the graph (Participants; Usages and/or Data exchanges), optionally compared to a threshold.

| Proof | Minimum needed | What the tools show |
|---|---|---|
| (1) nothing in `*.Domain` may use anything in `*.Infrastructure` | Selector by namespace pattern on both ends + forbidden edge | Every tool has this; it is the canonical example in all of them |
| (2) a class may reach `*.Infrastructure` only through an interface | The same forbidden-edge assertion, **plus a kind filter on the target selector**: forbid `[class] → [*.Infrastructure ∧ kind ≠ interface]`. No new assertion type is required. | No tool has a dedicated "only through an interface" verb. ArchUnitNET and NDepend get it by filtering the target set to non-interfaces; NetArchTest cannot say it in one rule because its dependency target is a string, not a filtered selection |
| (3) total number of Participants | Measure `count(selector)` | Only NDepend has it (trend metric `# Types`) |
| (4) total number of Interactions | Measure `count(edges)` — needs a decision on what one "Interaction" is | No tool ships it as a single number; NDepend can compute it (`Sum(t => t.TypesUsed.Count())`, as in its relational-cohesion rule) |

**Counts — reported facts, thresholds, or both?**

- **NetArchTest, ArchUnitNET**: neither. No count construct in the rule API; a rule's outcome is pass/fail plus the list of failing objects. (A test author can count `GetTypes()` / `GetObjects()` in ordinary C#, but that is test code, not rule vocabulary.)
- **BannedApiAnalyzers**: neither. The neighbouring Roslyn analyzer **CA1506** is **threshold-only and per-symbol** (unique type references of one type/method; `CodeMetricsConfig.txt`: `CA1506(Type): 120`); it has no whole-codebase total.
- **NDepend**: **both, as two separate constructs over the same query language.** A *trend metric* (`// <TrendMetric Name="# Types" Unit="Types" />`) is a reported fact, logged per analysis and charted, with no pass/fail. A *quality gate* (`failif value > N` / `warnif value > N`) or rule (`warnif count > N`) is a threshold with WARN/FAIL status. NDepend's default set ships the counts (`# Types`, `# Classes`, `# Interfaces`, `# Namespaces`, …) only as trend metrics, not as gates.

This repository's existing fitness functions are a third shape: **a count that is always recorded and also compared** — every content scorer returns a count stored in `RuleCounts` and a violation against `rule.Threshold` under operator `lte` (`internal/server/content_scoring.go:41-44`, `:63-77`).

Options for the decision in `calm-poc-1ub0.12` are laid out in §3.

---

## 2. Supporting detail — one concrete rule per tool, copied from the primary source

### 2.1 NetArchTest

From the README ([link](https://github.com/BenMorris/NetArchTest/blob/a761f63b694a6facd4be01fbc8fe2ae26579572e/README.md), "Examples"):

```csharp
// Classes in the presentation should not directly reference repositories
var result = Types.InCurrentDomain()
    .That()
    .ResideInNamespace("NetArchTest.SampleLibrary.Presentation")
    .ShouldNot()
    .HaveDependencyOn("NetArchTest.SampleLibrary.Data")
    .GetResult()
    .IsSuccessful;
```

Shape: `Types.<load>` → `That()` predicates (joined by `And()`/`Or()`) → `Should()`/`ShouldNot()` conditions → `GetResult()` or `GetTypes()` (README, "Writing rules").

Facts that matter for our vocabulary:

- The source selection is a predicate chain, but the **dependency target is a list of strings**, not a selection (`HaveDependencyOn(string)`, `HaveDependencyOnAny(params string[])`, Conditions.cs L627-L640). You cannot say "depends on *non-interface* types in namespace X" because the target cannot carry a kind filter.
- `ResideInNamespace("Foo")` is `FullName.StartsWith("Foo", InvariantCultureIgnoreCase)` (FunctionDelegates.cs L250-L256), so it also matches `Foo.Bar` and `FooBar`. A suffix pattern like `*.Infrastructure` needs `ResideInNamespaceEndingWith` / `ResideInNamespaceMatching` (regex, case-insensitive; Predicates.cs L556-L591).
- The result names failing **source types only** (`TestResult.FailingTypeNames`, TestResult.cs L43-L44).
- Policies add a name and description per rule and a reportable `PolicyResults` (README "Grouping rules into Policies"; `samples/NetArchTest.SampleRules/ExamplePolicies.cs` L19-L27):

```csharp
var architecturePolicy = Policy.Define("Passing Policy", "This policy demonstrated a valid passing policy with reasonable rules")
    .For(Types.InCurrentDomain)
    .Add(t =>
       t.That()
       .ResideInNamespace("NetArchTest.SampleLibrary.Presentation")
       .ShouldNot()
       .HaveDependencyOn("NetArchTest.SampleLibrary.Data"),
       "Enforcing layered architecture", "Controllers should not directly reference repositories"
    )
```

### 2.2 ArchUnitNET

From the user guide ([guide.md L146-L151](https://github.com/TNG/ArchUnitNET/blob/2e44945ed12019ff35bab5b91ac84f1ea47d064f/documentation/docs/guide.md), "3.1 Namespace Dependency Rule"):

```cs
IArchRule rule = Types().That().ResideInNamespace("Model").Should()
                    .NotDependOnAny(Types().That().ResideInNamespace("Controller"));
```

Named, reusable selections with a reason (guide.md L71-L78, L115-L118):

```cs
private readonly IObjectProvider<IType> ForbiddenLayer =
    Types().That().ResideInNamespace("ForbiddenNamespace").As("Forbidden Layer");
...
IArchRule exampleLayerShouldNotAccessForbiddenLayer = Types().That()
    .Are(ExampleLayer).Should().NotDependOnAny(ForbiddenLayer)
    .Because("it's forbidden");
exampleLayerShouldNotAccessForbiddenLayer.Check(Architecture);
```

Cycles over namespace slices (guide.md L230-L243):

```cs
IArchRule rule = Slices().Matching("Module.(*)").Should()
                    .BeFreeOfCycles();
```

A declarative, non-code rule file — the allowed-edges diagram (guide.md L263-L281):

```plantuml
@startuml
[Model] <<Model.*>>
[Controller] <<Controller.*>>

[Controller] --> [Model]
@enduml
```

"a class that resides in the namespace Model accessing a class in the namepace Controller would be reported as a violation. Only dependencies specified in the PlantUML diagram are considered. So any unknown dependency (e.g. View.*) will be ignored." The stereotype is a **regex** over the namespace (guide.md L301).

Facts that matter for our vocabulary:

- Both ends of a dependency assertion are **selections**, and a selection can start from `Classes()` or `Interfaces()` (ArchRuleDefinition.cs L33, L43). This is what makes "only through an interface" composable.
- Three distinct namespace semantics are spelled out as three verbs: exact, or-below, regex (TypeExtensions.cs L242-L260). The slice pattern mini-language (`(*)`, `(**)`, `*`, `..`, alternatives) deliberately rejects regex syntax (guide.md L187-L200).
- Failure message = generated rule description + one line per failing object (EvaluationResultExtensions.cs L10-L31).
- `FreezingArchRule` stores known violations so only new ones fail (guide.md L223; `ArchUnitNET/Fluent/Freeze/`).

### 2.3 NDepend (CQLinq)

Default rule ND1403, copied from the NDepend default-rules explorer (<https://www.ndepend.com/default-rules/NDepend-Rules-Explorer.html?ruleid=ND1403>), abridged at the marked point:

```csharp
// <Name>UI layer shouldn't use directly DB types</Name>
// <Id>ND1403:UILayerShouldntUseDirectlyDBTypes</Id>

warnif count > 0

// UI layer is made of types using a UI framework
let uiTypes = Application.Types.UsingAny(Assemblies.WithNameIn(
   "Microsoft.AspNetCore", "PresentationFramework", "System.Windows", "System.Windows.Forms", "System.Web"))

// You can easily customize this part to define what are DB types.
let dbTypes = ThirdParty.Assemblies.WithNameIn("System.Data", "EntityFramework", "NHibernate").ChildTypes()
              .Except(ThirdParty.Types.WithNameIn("DataSet", "DataTable", "DataRow"))

from uiType in uiTypes.UsingAny(dbTypes)
let dbTypesUsed = dbTypes.Intersect(uiType.TypesUsed)
// … debt / severity columns omitted …
select new { uiType, dbTypesAndMembersUsed, … }
```

Namespace-selected variant, copied from NDepend's own MCP-server prompt for architecture violations ([NDMCP/CodeQueryFeature_ARCHITECTURE_VIOLATION.cs#L46-L51](https://github.com/ndepend/NDepend.MCP.Server/blob/98f5e21b36bb99dca7a06594578faee163093acb/NDepend.Mcp.Tools/Tools/CodeQuery/CodeQueryFeature_ARCHITECTURE_VIOLATION.cs#L46-L51)):

```csharp
// DIP violation: Business/Domain depending on Infrastructure/Data concretions
let bizTypes= Application.Namespaces.WithNameWildcardMatchIn("*Business*","*Domain*").ChildTypes()
let infraTypes= Application.Namespaces.WithNameWildcardMatchIn("*Data*", "*Infra*").ChildTypes().ToHashSetEx()
from tBiz in bizTypes.UsingAny(infraTypes)
let infraUsed = tBiz.TypesUsed.Intersect(infraTypes)
select new { tBiz, infraUsed, Violation = "DIP violation" }
```

The same repository shows a table-driven layering rule: a `layers` array of `{Name, Types}` and a `forbiddenDeps` array of `{From, To}` pairs iterated by one query ([NDMCP/CodeQueryFeature_CLEAN_ARCHITECTURE.cs#L153-L196](https://github.com/ndepend/NDepend.MCP.Server/blob/98f5e21b36bb99dca7a06594578faee163093acb/NDepend.Mcp.Tools/Tools/CodeQuery/CodeQueryFeature_CLEAN_ARCHITECTURE.cs#L153-L196)) — structurally the nearest thing in the survey to "named layers + list of forbidden pairs".

Counts as facts (default trend metric, rules explorer; and <https://www.ndepend.com/docs/trend-monitoring>):

```csharp
// <TrendMetric Name="# Interfaces" Unit="Types" />
Application.Types.Where(t => t.IsInterface)
```

Counts as thresholds (<https://www.ndepend.com/docs/quality-gates>, "Creating and Customizing Quality Gates"):

```csharp
// <QualityGate Name="Percentage Code Coverage" Unit="%" />
failif value < 70%
warnif value < 80%
codeBase.PercentageCoverage
```

Facts that matter for our vocabulary:

- One language, four roles distinguished only by a header: plain **query** (facts), **rule** (`warnif count > 0` → issues), **trend metric** (scalar/row-count logged over time), **quality gate** (`failif`/`warnif` thresholds → PASS/WARN/FAIL) (cqlinq-syntax "Introduction"; quality-gates "What is the difference between Quality Gates and Rules?").
- A two-level threshold (`warnif` and `failif` on the same value) is first-class.
- Violation rows carry **both ends** of the offending edge (`uiType` and `dbTypesUsed`), unlike NetArchTest.
- The rule vocabulary is unbounded (arbitrary C# LINQ, compiled on the fly); rules are data to NDepend but code to a reader.

### 2.4 Roslyn-analyzer approaches

`Microsoft.CodeAnalysis.BannedApiAnalyzers` — sample entries copied from Help.md:

```txt
T:N.BannedType;Don't use BannedType
M:N.BannedType.BannedMethod(System.Int32);Don't use BannedMethod
N:N
```

Wiring (Help.md):

```xml
<ItemGroup>
  <AdditionalFiles Include="BannedSymbols.txt" />
</ItemGroup>
```

Facts that matter for our vocabulary:

- A rule is **only a target**: an exact symbol ID and an optional message. Using a type inside a banned namespace is reported against the namespace entry (SymbolIsBannedAnalyzerBase.cs L350-L361). There is no pattern matching and no source selector; "who may not use it" is decided by which project's build includes the file. Proof (1) therefore needs one `N:` line per concrete `…Infrastructure` namespace, placed in each `…Domain` project — it works only where layers are separate projects, and `*.Infrastructure` cannot be written as a pattern.
- Evaluation is in the compiler on source, so the diagnostic lands on the exact usage (RS0030, Warning by default; SymbolIsBannedAnalyzer.cs L21-L30).
- No interface-only, no cycle, no count assertions.

Threshold-style Roslyn rule for contrast — **CA1506** "Avoid excessive class coupling" (`dotnet/docs` ca1506.md): "measures class coupling by counting the number of unique type references that a type, method, field, property, or event contains"; default threshold 95 for types; configured in `CodeMetricsConfig.txt`:

```txt
CA1506(Method): 60
CA1506(Type): 120
```

It is per-symbol and threshold-only; it does not report the number unless the threshold is exceeded.

A bespoke `DiagnosticAnalyzer` could express anything (this repo already has `tools/roslyn-analyzer`), but that is "write code", not an existing rule vocabulary, and was not surveyed further.

### 2.5 This repository's closest existing shape

`layer-sovereignty` (`internal/govconfig/settings.go:22-40`):

```go
type LayerRule struct {
	Name              string   `json:"name"`
	Paths             []string `json:"paths"`
	ForbiddenPatterns []string `json:"forbidden-patterns"`
```

Example config from the tests (`internal/govconfig/settings_test.go:33-39`):

```json
"layer-sovereignty": {
  "layers": [
    { "name": "bronze", "paths": ["src/bronze/**"], "forbidden-patterns": ["\\bsilver\\.", "\\bgold\\."] },
```

- **Selection (source)**: file **path glob** (`**`, `*`, `?`; `settings_test.go:12-15`), compiled to regex at parse time (`settings.go:183-203`). Not namespace, not type.
- **Selection (target)**: none — the target is a **regex over the file's text** (`settings.go:205-212`, `ForbiddenMatches` at `:114-122`). It is a textual match, not a compiler-established reference, and it has no notion of kind (interface vs class).
- **Assertion**: "files in this layer must not contain these patterns"; the scorer returns the number of distinct matching patterns (`internal/server/content_scoring.go:131-162`).
- **Count + threshold**: the count is always written to `RuleCounts` and a violation carries `Value` and `Limit: input.rule.Threshold`; the scorer runs only if the governance pattern declares the rule with operator `lte` (`content_scoring.go:41-44`, `:63-77`, `:150-153`). **Note:** as written, `layerSovereigntyViolations` emits a violation whenever `len(matches) > 0` and does not itself compare against the threshold (`content_scoring.go:145-148`); I did not trace whether a later stage filters by threshold.
- **Where rules live**: JSON in `configs/<repo>/config.json` under `fitness-function-settings`, unknown keys rejected (`settings.go:61-65`, `:124-129`), enabling without layers is an input error (`settings.go:172-176`).
- **Report**: one violation per file, message naming file, layer(s), count, limit and the matched patterns, with a remediation sentence ("Route access through the layer's sanctioned interface…", `content_scoring.go:154-160`).

Structurally it is closest to NDepend's `layers` + `forbiddenDeps` table and to BannedSymbols.txt (declarative data, server-owned), and furthest from NetArchTest/ArchUnitNET (rules as test code inside the governed repository — which a governed repository could weaken).

---

## 3. Synthesis — options, not a decision

### 3.1 Proof (1): forbidden edge between namespace-selected sets

All four tools agree on the shape `from-selector` ✕ `to-selector`. The open choices are in the selector:

| Choice | Option A | Option B | Option C |
|---|---|---|---|
| Namespace pattern syntax | **Glob over dotted segments** (`*.Domain`, `Acme.**`) — matches the ticket's notation and this repo's path-glob precedent; ArchUnitNET's slice patterns are the worked example of a segment-aware mini-language | **Regex** — NetArchTest `…Matching`, ArchUnitNET `…Matching` and PlantUML stereotypes, and this repo's `forbidden-patterns` | **Exact / or-below** only — ArchUnitNET `ResideInNamespace` / `ResideInNamespaceOrBelow`; cannot express `*.Domain` |
| "In `X`" includes child namespaces? | Implicit prefix (NetArchTest `ResideInNamespace`; also matches `XY`) | Explicit separate verb (ArchUnitNET `OrBelow`) | Pattern decides (`X` vs `X.**`) |
| How the pair is written | Each rule is one `{from, to}` pair (NetArchTest, ArchUnitNET) | Named layers + a list of forbidden `{from, to}` names (NDepend clean-architecture query; nearest to today's `layers`) | Allowed-edges whitelist; everything undeclared between declared components is forbidden (ArchUnitNET PlantUML) |

### 3.2 Proof (2): only through an interface

No surveyed tool has a dedicated verb. Two encodings exist, and they correspond to two different readings of the proof:

- **Reading A — the target must be an interface.** "A class may use a Participant in `*.Infrastructure` only if that Participant is an interface." Encoding: the forbidden-edge assertion of proof (1) with a **kind filter on the target selector**. Constructed (not copied) examples of what that looks like in each tool's verified API:
  - ArchUnitNET: `Classes().Should().NotDependOnAny(Classes().That().ResideInNamespaceMatching(@"\.Infrastructure$"))` — target set starts from `Classes()`, so interfaces are not in it.
  - NDepend: `infraTypes.Where(t => !t.IsInterface)` as the used set in the DIP query above.
  - NetArchTest: not expressible in one rule (string targets). BannedApi: not expressible.
  - Cost to our vocabulary: one optional `kind` attribute on a selector. Nothing else.
- **Reading B — dependency inversion.** The interface lives outside Infrastructure (e.g. in Domain) and Infrastructure implements it; callers have **no** static Usage of anything in `*.Infrastructure`. Then proof (2) is proof (1) with a wider source selector, plus an **exception** for the composition root that must name the concrete classes. Cost to our vocabulary: no kind filter, but an "except these participants/namespaces" clause on the source selector. (NetArchTest `And().DoNotResideInNamespace…`, ArchUnitNET `.And().DoNotResideInNamespace(…)`, NDepend `.Except(…)` all provide this.)

A third, stricter option exists only in NDepend-style free queries: also require that the **Data exchanges** crossing the allowed interface Usage are not Infrastructure classes (an interface whose method returns a concrete Infrastructure type leaks it). None of the fluent tools can state this; our graph has the data to.

Under either reading, which side is constrained by "a class" (classes only, or records too? interfaces extending Infrastructure interfaces?) is undetermined by the proof's wording.

### 3.3 Proofs (3) and (4): counts

| Option | What it is | Precedent |
|---|---|---|
| **Fact only** | The totals are reported (status output, report, CALM-free summary); no rule vocabulary needed, no pass/fail | NDepend trend metrics; NDepend ships `# Types`, `# Classes`, `# Interfaces` only this way |
| **Threshold only** | A rule `count(X) <= N`; the number surfaces only on violation | CA1506 (per symbol) |
| **Both, separate constructs** | A measure definition, plus an optional gate that references it with warn/fail levels | NDepend trend metric + quality gate (`warnif` / `failif`) |
| **Both, one construct** | Every measure is always recorded and always compared with an operator and limit | This repo's `RuleCounts` + `Threshold` + `lte` (`content_scoring.go:41-77`) |

Related vocabulary choices the tools expose:

- **Scope of a count**: whole graph (proofs 3 and 4 as worded) vs. `count(selector)` / `count(edges from A to B)`. NDepend's counts are always "count of a query", so a selector-scoped count costs nothing extra once selectors exist; proof (1) is then literally `count(edges from *.Domain to *.Infrastructure) <= 0`, which is exactly NDepend's `warnif count > 0`. That unification (every rule is a count with a limit) is the smallest possible vocabulary — **one construct** — at the price of less readable rules. The alternative is two constructs (forbidden-edge; measure).
- **Two-level thresholds** (warn at one value, block at another) are first-class only in NDepend; this repo decides warn-vs-block per repository via `enforcement-mode` (`settings_test.go:26`).
- **Baseline / ratchet** ("no more than today") exists in ArchUnitNET (`FreezingArchRule`) and NDepend (baseline diff); it is the usual way a count threshold is introduced into an existing codebase.

### 3.4 Where rules live and what a violation says

| Option | Precedent | Fit with "server-side authority; governed repo cannot weaken it" |
|---|---|---|
| Declarative data in `configs/<repo>/config.json` | this repo's `layer-sovereignty`; BannedSymbols.txt; NDepend `.ndrules` | Direct fit |
| Diagram file as the rule | ArchUnitNET PlantUML | Fits if the file is server-side |
| Rules as code in the governed repo's tests | NetArchTest, ArchUnitNET | Conflicts: the agent can edit the tests |
| Free query language | NDepend CQLinq | Fits if server-side, but needs an evaluator and is not a "small vocabulary" |

Violation content, from least to most specific: failing source type only (NetArchTest) → rule description + failing object lines (ArchUnitNET) → both ends of each offending edge plus a templated explanation and how-to-fix (NDepend) → exact source location of the usage (Roslyn RS0030). This repo's current message already carries file, layer, count, limit, matches and a remedy sentence.

---

## 4. Open questions this raised

1. **What is one "Interaction" for proof (4)?** `CONTEXT.md:55-72` defines Participant, Usage, Data exchange, Interaction graph and Interaction rule, but not "Interaction". Candidates: number of Usages; Usages + Data exchanges; distinct ordered Participant pairs. NDepend counts distinct type→type pairs (`TypesUsed`).
2. **Which reading of proof (2)** — target-must-be-an-interface (kind filter) or dependency inversion (no Usage at all, with a composition-root exception)? They need different vocabulary (§3.2).
3. **Do Data exchanges participate in proof (2)?** An interface method that returns or accepts a concrete Infrastructure class satisfies Reading A while still coupling the caller.
4. **Namespace pattern semantics**: glob vs regex; does `*` cross dots; is `X` implicitly "X or below"; case sensitivity. NetArchTest's prefix-on-full-name behaviour (`Foo` matches `FooBar`) is a concrete trap to avoid.
5. **Exceptions / allow-lists** (composition root, tests, generated code): every tool has an escape hatch (`And().DoNotResideIn…`, `.Except(…)`, `JustMyCode`, `#pragma`); under server-side authority, who may add one?
6. **Baseline for existing violations and counts** (freeze/ratchet) — in scope for the MVP or not?
7. **Violation granularity**: per offending edge with both Participants named, per source Participant, or per file as today's fitness functions do?
8. **Counts: recorded always, or only when a rule asks?** This repo's current pattern records every scored count; NDepend separates measuring from gating.
9. `layerSovereigntyViolations` appears to raise a violation for any non-zero match count regardless of `Threshold` (`internal/server/content_scoring.go:145-148`). Whether a later stage applies the threshold was not traced; if Interaction rules reuse this path, that behaviour should be confirmed.

## 5. Not verified

- **NDepend was not run.** All NDepend statements come from its documentation site, its default-rules explorer page, and prompt text in its first-party MCP-server repository. The MCP prompt files are written for an LLM; they are first-party but are not the product's reference documentation, and the queries in them were not executed.
- The NDepend claim that rules can be stored in C#/VB source is taken from one sentence on the rule-file page; the linked page was not read.
- **No tool was executed**; behaviour is read from source and docs. In particular NetArchTest's exact string-target matching was read from the `NamespaceTree` doc comment, not traced through `TypeDefinitionCheckingContext`.
- "NetArchTest has no cycle/slice construct" is based on the file listing of `src/NetArchTest.Rules` at commit `a761f63`; forks (e.g. NetArchTest.eNhancedEdition) were not surveyed.
- ArchUnitNET `ResideInNamespaceMatching` is described as a regex on the strength of guide.md L301 and the method name; `FullNameMatches` was not opened.
- How RS0030 severity is escalated to a build error was not read from a primary source here (standard analyzer configuration is assumed; only CA1506's `dotnet_diagnostic.<id>.severity` example was seen).
- Whether Visual Studio's code-metrics feature reports class coupling as a plain fact was not checked.
