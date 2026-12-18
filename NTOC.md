# NTOC & PI
## No Training, Only Code — Predicting Intelligence

**Document type:** Universal architecture and research specification  
**Status:** Proposed architecture; experimental and evolving  
**Scope:** All independent NTOC/PI implementations, including LIA  
**Core philosophy:** Explicitly constructed computational mechanisms, structured knowledge, relationships, prediction, reasoning, and measurable software development.

---

# 0. Document Purpose and Status

This document defines the shared principles, concepts, proposed architecture, development practices, and measurement frameworks of **NTOC** and **PI**. It combines the original NTOC documentation with the later additions concerning universal scope, Modular Code Cells (MCC), the NTOC Complexity Index (NCI), the distinction between engine capability and available resources, and the NTOC Context, Deliberation & Throughput standard (NCDT).

The document is intended to be the central reference for the architecture. It distinguishes:

- **Principles:** the ideas an implementation must follow to identify with the NTOC/PI approach.
- **Proposed architecture:** mechanisms that implementations may adopt or adapt.
- **Optional standards:** shared organizational or measurement frameworks such as MCC, NCI, and NCDT.
- **Research goals:** capabilities that must be demonstrated through implementation and independent evaluation, not assumed to exist.

NTOC and PI are universal concepts. **LIA is one implementation, not the definition or limit of the architecture.** Independent developers may create their own implementations using different languages, algorithms, knowledge representations, memory systems, and interfaces.

This is a research and engineering specification, not proof that code-first systems have already achieved general intelligence or can outperform every conventional AI system. Claims about capability, efficiency, context capacity, or cost must be supported by reproducible measurements.

# 1. Introduction

Modern artificial intelligence is strongly associated with machine learning, neural networks, large datasets, learned numerical parameters, specialized hardware, and computationally expensive training and inference. These approaches have produced powerful systems, but they are not the only architecture worth investigating.

**NTOC — No Training, Only Code** explores a different approach: constructing the mechanisms of an intelligent software system explicitly through code, algorithms, structured knowledge, and designed relationships, rather than relying on conventional neural-network training as the source of its core capabilities.

**PI — Predicting Intelligence** describes the intended intelligence architecture and behavior associated with this approach. It emphasizes interpreting information, identifying relevant knowledge, connecting relationships, predicting meanings and outcomes, reasoning over alternatives, and constructing useful responses.

The objective is not merely to build a database that returns stored answers or a chatbot that selects a fixed sentence for each phrase. The research question is whether sufficiently capable algorithms and knowledge structures can combine available information, derive justified conclusions, adapt to context, and solve increasingly broad classes of problems without conventional neural-network training.

The first implementation associated with this project is LIA. Its versions are experiments in implementing NTOC/PI principles; they do not define the universal architecture.

# 2. Definitions and Relationship

## 2.1 NTOC — No Training, Only Code

NTOC is the code-first architectural philosophy. Its core intelligence mechanisms are deliberately implemented and inspectable software procedures, rather than capabilities acquired by conventionally training a neural network.

An NTOC implementation may use:

- Explicit algorithms and procedures.
- Structured facts and knowledge representations.
- Typed semantic relationships.
- Rule systems and inference procedures.
- Language-processing and interpretation mechanisms.
- Prediction and planning algorithms.
- Working, short-term, and long-term memory.
- Retrieval, ranking, and composition systems.
- Validation, uncertainty, and contradiction handling.
- Conventional databases, storage, and computing infrastructure.

NTOC does not mean that software cannot process data, use statistical calculations, optimize indexes, or improve through development. Developers can use algorithms to organize knowledge, tune deterministic configuration, evaluate alternatives, and improve performance. The defining distinction is that the core intelligence mechanisms are explicitly constructed rather than obtained through conventional neural-network training.

Unless an implementation explicitly declares a different experimental variant, NTOC's defining approach does not depend on pretrained neural models, backpropagation, gradient-descent training of neural weights, or external LLM APIs as its intelligence engine.

## 2.2 PI — Predicting Intelligence

PI is the proposed intelligence architecture associated with NTOC. It describes the computational behavior an implementation is intended to provide.

A PI system aims to:

1. Interpret incoming information and user intent.
2. Identify concepts, entities, constraints, and relevant context.
3. Retrieve and assess available knowledge.
4. Identify and traverse meaningful relationships.
5. Predict possible meanings, missing information, consequences, and outcomes.
6. Generate and compare possible approaches or conclusions.
7. Perform appropriate reasoning and problem-solving operations.
8. Test and verify results where possible.
9. Construct a relevant response or action.
10. Track uncertainty and acknowledge when evidence is insufficient.

Prediction is broader than next-word prediction. It may include predicting intended meaning from misspelled text, selecting relevant facts, estimating consequences, identifying likely missing information, or evaluating which response best satisfies a request. Prediction alone does not establish intelligence; its usefulness and reliability must be evaluated.

## 2.3 Relationship Between NTOC and PI

- **NTOC describes how the system is constructed:** through explicit code and designed computational mechanisms, without conventional neural-network training as the source of its intelligence.
- **PI describes the intended intelligence architecture and behavior:** interpreting, connecting, predicting, reasoning, planning, and responding.
- **An implementation** is a particular system built according to these principles.
- **LIA** is one such implementation.

The architecture can be represented conceptually as:

```text
NTOC principles
      |
      v
Explicit algorithms + knowledge representations
      |
      v
Relationships + memory + language processing
      |
      v
Prediction + reasoning + planning
      |
      v
PI capabilities and observable behavior
      |
      v
An implementation (for example, LIA)
```

This is a conceptual relationship, not a claim that every implementation contains every component or already demonstrates every capability.

# 3. Fundamental Principles

## 3.1 Explicitly Constructed Mechanisms

The mechanisms responsible for system behavior should be identifiable in the implementation. Developers should be able to inspect, test, replace, and improve algorithms and representations rather than treating all capability as an opaque result of learned weights.

## 3.2 More Than Simple Rules

NTOC is not limited to a collection of direct `if/then` responses. Simple rules can be useful components, but the broader goal is to create mechanisms that combine information and relationships to produce conclusions or outputs that were not stored as complete answers.

For example, a system may contain:

- Birds are animals.
- Animals require energy.
- Food provides energy.
- Birds consume food.

Algorithms can connect these statements to answer questions or derive consequences. The value comes from the validity of the relationships and the inference procedures, not from simply retrieving a matching sentence.

## 3.3 Connected Knowledge

Knowledge should not be represented only as isolated facts. Concepts should be connected through explicit relationship types such as `is_a`, `part_of`, `requires`, `causes`, `produces`, `contains`, `uses`, `contradicts`, or `similar_to`.

The system must define what each relationship means and under which conditions it can be combined with other relationships. A graph of links alone is not reasoning; the engine must interpret and validate the links.

## 3.4 Context-Sensitive Interpretation

The same words can mean different things in different contexts. A PI system should consider previous messages, current subject, user intent, constraints, ambiguity, relevant knowledge, and conversational state. It should not treat every input as an isolated string.

## 3.5 Prediction Before Response

The system should evaluate what the user likely means, what information is relevant, and which response or action best satisfies the request. It should not rely exclusively on matching an input to a prewritten sentence.

## 3.6 Continuous Development Without Conventional Training

NTOC systems improve through software engineering and explicit knowledge development:

1. Identify a weakness or limitation.
2. Determine whether it is a resource limitation, an engine limitation, or both.
3. Design an appropriate change.
4. Implement the algorithm, representation, or resource update.
5. Test the change against relevant and held-out cases.
6. Measure regressions and improvements.
7. Revise or revert when results do not support the change.

Adding more data or templates is not a substitute for improving algorithms when the engine cannot use existing resources effectively.

# 4. Universal Scope and Independent Implementations

NTOC and PI are universal architectures and concepts, not systems exclusive to LIA or to the original creator's implementation.

Independent developers may create NTOC/PI systems using different:

- Programming languages.
- Source-code organizations.
- Knowledge representations.
- Language-processing methods.
- Reasoning and prediction algorithms.
- Memory and retrieval architectures.
- Template or compositional systems.
- Hardware and deployment environments.
- Interfaces and intended applications.

An independent implementation does not need to reproduce LIA's internal design. It should document how it follows the NTOC principles, what PI capabilities it implements, and which optional standards it adopts.

The existence, limitations, or roadmap of LIA do not define the limits of NTOC or PI. LIA is the original creator's implementation and an experimental project through which the architecture can be developed and evaluated.

# 5. Proposed PI Architecture

The following components describe a possible mature PI architecture. They are functional areas, not mandatory separate processes, files, or classes. A small implementation may combine them; a large implementation may split them into many modules or cells.

## 5.1 Input Processing

Receives text or other supported input and prepares it for interpretation. Responsibilities may include tokenization, sentence segmentation, punctuation handling, normalization, formatting detection, spelling-error detection, and preservation of structural information.

Input processing should preserve useful details rather than normalize away meaning, such as negation, code formatting, names, units, or quoted text.

## 5.2 Language Interpretation

Attempts to identify the meaning and structure of the user's input. It may analyze vocabulary, morphology, syntax, grammatical roles, question types, intent, entities, constraints, ambiguity, and conversation context.

Equivalent requests should be recognized even when expressed differently. For example, “can u tell me the weather” and “could you tell me what the weather is like?” should be recognized as closely related requests.

A central challenge is handling unfamiliar expressions and novel combinations rather than only known phrases. When ambiguity materially affects the answer, the system should preserve alternative interpretations or ask a focused clarification question.

## 5.3 Knowledge Representation and Knowledge Engine

Stores and manages structured information, which may include entities, people, places, objects, properties, events, concepts, categories, definitions, facts, rules, and relationships.

A representation might contain:

```text
Entity: Dog
Category: Mammal
Properties: has biological needs; can hear sounds
Relationships:
  is_a -> Mammal
  is_a -> Animal
```

The engine should distinguish at least:

- Supplied or sourced information.
- Derived conclusions.
- Hypotheses or uncertain proposals.
- Unknown or unavailable information.

Where appropriate, facts should include provenance, confidence or uncertainty, timestamps, scope, and revision history. Confidence must not be presented as proof of correctness.

## 5.4 Relationship and Connection Engine

Represents and processes connections between concepts and facts. It may support typed relations such as:

- `is_a` / category membership.
- `part_of` / `contains`.
- `causes` / `contributes_to`.
- `requires` / `depends_on`.
- `produces` / `provides`.
- `uses` / `used_by`.
- `similar_to` / `analogous_to`.
- `contradicts` / `incompatible_with`.

The engine must define direction, transitivity, inheritance, exceptions, and validity rules for each relation. For example, not every relation can be safely inherited through a category hierarchy. The system should avoid deriving conclusions merely because two concepts share a keyword or are connected by an arbitrary path.

## 5.5 Reasoning Engine

Uses knowledge, relationships, constraints, and context to evaluate conclusions. Possible methods include deduction, forward chaining, backward chaining, graph traversal, constraint satisfaction, causal reasoning, analogy, hypothesis generation, induction with explicit limits, and contradiction detection.

Example:

```text
Premise 1: All mammals are animals.
Premise 2: Dogs are mammals.
Conclusion: Dogs are animals.
```

The engine should preserve the premises and inference path supporting a derived conclusion. More advanced reasoning must address incomplete information, uncertainty, exceptions, conflicting evidence, and invalid inference paths.

## 5.6 Prediction Engine

Evaluates possible interpretations, relevant information, outcomes, and candidate responses. It may predict user intent, likely word meanings, consequences, missing information, relevant knowledge, and useful next steps.

Predictions should be evaluated against observations or benchmark outcomes. A high internal confidence score does not guarantee correctness.

## 5.7 Template Intelligence and Compositional Language

Templates and reusable components may provide language, structure, knowledge, and procedural resources. A PI system may retrieve, rank, adapt, combine, and compose these resources.

A template library must not be treated as a collection of complete answers only. Depending on the implementation, resources may include:

- Words and vocabulary entries.
- Phrases and sentence fragments.
- Grammatical and syntactic patterns.
- Sentence and response structures.
- Semantic patterns and intent descriptions.
- Domain-specific facts and explanations.
- Reasoning patterns and reusable procedures.
- Programming components and code structures.

A compositional engine may select words or components from available templates and combine them to construct new sentences and outputs. The result need not exist as a complete stored sentence beforehand.

Composition must preserve grammar, meaning, intent, constraints, and factual consistency. The engine should not assume that any arbitrary combination of individually valid components produces a valid response. It should evaluate compatibility, resolve references, handle agreement and word order, and verify the constructed result.

Template retrieval and composition are capabilities of the engine, while the template library is a set of available resources. These must be measured separately; see Section 10.

## 5.8 Language Generation and Response Construction

Converts internal representations, conclusions, and selected resources into readable output. Responsibilities may include sentence construction, vocabulary selection, grammar, tone, explanation, clarification questions, formatting, and repetition control.

The system should communicate the result faithfully. It must not make unsupported claims about actions it has not performed, facts it has not verified, or memories it has not stored.

## 5.9 Memory Architecture

A PI implementation may use several memory layers:

- **Working memory:** information and intermediate results needed for the current reasoning cycle.
- **Conversation or short-term memory:** recent messages and active conversational context.
- **Long-term memory:** durable facts, preferences, or information intentionally retained between sessions.
- **Knowledge memory:** structured facts and relationships available to the system.
- **Archive memory:** older conversations or records stored externally and selectively retrieved.

Memory should support relevance-based retrieval, provenance, correction, export, privacy controls, and deletion. A large archive does not automatically constitute a large effective context window; see NCDT in Section 12.

## 5.10 Planning and Action Execution

A more capable PI system may decompose objectives into steps, identify dependencies, choose tools or procedures, monitor progress, handle failures, and revise plans. Planning should distinguish proposed actions from completed actions and should apply appropriate safety and permission checks before external or destructive operations.

## 5.11 Verification and Validation

Validation may examine:

- Unsupported assumptions or missing premises.
- Invalid inference steps.
- Contradictions and conflicting evidence.
- Incorrect calculations.
- Unfilled placeholders or malformed output.
- Code syntax, execution, and test results.
- Whether the result satisfies the user's actual constraints.

Verification is important but is only one part of reasoning. A PI system should investigate and develop candidate solutions before final verification, not merely generate an answer and check it afterward.

The system should be able to state that it does not know, identify uncertainty, or request missing information when necessary.

# 6. Knowledge, Inference, and Generalization

## 6.1 Facts Are Not Enough

A database can store facts and a search engine can retrieve them. A PI system additionally needs mechanisms that interpret relationships and apply valid procedures to combine information.

For example:

```text
[Bird] --is_a--> [Animal]
[Animal] --requires--> [Energy]
[Food] --provides--> [Energy]
```

These representations may support useful inference, but only if the engine understands the semantics and conditions of each relation.

## 6.2 Retrieval Versus Inference

A result should be classified appropriately:

- **Retrieved:** found directly in stored information.
- **Derived:** logically or procedurally derived from identified premises.
- **Hypothesized:** proposed as a possibility but not established.
- **Generated:** constructed as language or an artifact from representations and components.

A novel sentence is not necessarily a novel inference. Benchmarks should distinguish memorized answers, retrieval, valid derivation, and generalization to new combinations or held-out problems.

## 6.3 Language Variation Without Conventional Training

Human language includes abbreviations, misspellings, slang, incomplete sentences, sarcasm, metaphors, ambiguity, and context-dependent meanings. Potential programmed techniques include dictionaries, character similarity, typo correction, segmentation, parsing, semantic relationships, intent scoring, context-sensitive interpretation, and candidate evaluation.

For example, “whats teh capital of france” may be normalized, interpreted as a question about France, and answered by retrieving a supported capital relationship. The objective is to handle different expressions of the same meaning, not simply memorize the exact input.

## 6.4 Generalization as a Research Test

A central research question is whether a PI system can solve problems not explicitly anticipated by its developers. This must be tested with held-out examples, unfamiliar wording, new combinations of known facts, changed constraints, and adversarial or messy inputs. Success on examples used to build the system is not sufficient evidence of broad generalization.

# 7. NTOC Cellular Architecture — Modular Code Cells (MCC)

MCC is an **optional code-organization framework** for making NTOC/PI implementations easier to navigate, inspect, test, and modify as they grow. It is inspired by the idea of individually identifiable functional cells, but it is a software organization method, not a claim that software cells behave biologically.

## 7.1 Code Cell Concept

A Code Cell is an identifiable section of code with a defined responsibility. A cell should have:

- A unique identifier.
- A descriptive name.
- A clear responsibility.
- An implementation.
- Optional dependencies.
- A defined interface or contract with other components.

Examples:

- `CELL-001`: Language Interpretation.
- `CELL-002`: Typo Detection.
- `CELL-003`: Knowledge Retrieval.
- `CELL-004`: Relationship Analysis.
- `CELL-345`: Predictive Reasoning.

## 7.2 Cell Identification

A Python implementation might use markers such as:

```python
# <NTOC_CELL id="CELL-345" name="Predictive Reasoning">
def predict_next_concept(context):
    # Prediction implementation
    pass
# </NTOC_CELL>
```

Other programming languages may use equivalent comment markers or language-appropriate metadata. MCC is not Python-only.

## 7.3 Discovery and Management

A development tool may scan source files and build an index of cell IDs, names, locations, interfaces, and dependencies. Tools may support locating, inspecting, creating, modifying, replacing, testing, and versioning cells.

Useful validation includes detecting duplicate IDs, missing dependencies, duplicate functionality, broken interfaces, untested cells, and incompatible changes. Automated modification should preserve backups and run relevant tests.

## 7.4 Optionality and Scaling

MCC should support different project sizes:

- Single-file PI experiments.
- Small modular systems.
- Large multi-file architectures with many engines and cells.

There is no mandatory file count, project size, or language. Developers choose the organization appropriate to their implementation. MCC provides an optional way to manage complexity; it is not a condition for being an NTOC/PI system.

# 8. NTOC Development and Quality Principles

## 8.1 Diagnose Before Expanding

When a system fails, determine why. The failure may arise from missing resources, weak retrieval, incorrect interpretation, invalid relationships, insufficient reasoning, poor composition, or verification defects. Do not automatically respond to every failure by adding more templates.

## 8.2 Resource and Engine Improvements

Resource improvements add or correct information and reusable components. Engine improvements make the system better at finding, interpreting, connecting, transforming, and using what is available. Both are important, but they solve different problems.

## 8.3 Quality Over Raw Quantity

Template, fact, rule, and algorithm counts are descriptive statistics, not proof of capability. Resources should be checked for duplication, correctness, relevance, language quality, metadata accuracy, provenance, and usefulness. Near-duplicates and low-quality material can harm retrieval and composition.

## 8.4 Regression Testing

Every meaningful change should be tested against:

- Existing behavior that must remain functional.
- New examples targeting the change.
- Held-out examples not used during implementation.
- Messy, ambiguous, misspelled, and adversarial inputs.
- Performance and memory constraints.

Record the test set, version, results, and known limitations. Avoid using only tests written alongside the implementation as evidence of general capability.

## 8.5 Reproducibility and Honest Reporting

Publish enough information to reproduce important results: software version, hardware, dependencies, datasets, test methodology, thresholds, resource settings, and measured outcomes. Separate measured results from estimates, hypotheses, targets, and future ambitions.

# 9. NTOC Complexity Index (NCI)

## 9.1 Purpose

The **NTOC Complexity Index (NCI)** is a proposed measurement framework for evaluating the capability of a PI engine across five dimensions. It is designed for NTOC/PI architectures rather than relying exclusively on neural-network parameter counts.

**NCI measures PI engine capability. It does not measure template quantity, archive size, or neural-network parameters.**

NCI is a proposed framework, not an established scientific standard. Its scoring procedures, test suites, and weighting must be documented, validated, and refined through independent evaluation.

## 9.2 Five Dimensions

- **K — Knowledge:** The engine's capability to represent, organize, retrieve, assess, update, and manage knowledge. This concerns knowledge handling capability, not simply the number of stored facts.
- **R — Relationships:** The engine's capability to represent, interpret, validate, traverse, and use typed relationships, including handling direction, scope, exceptions, and invalid combinations.
- **A — Algorithms:** The range, quality, correctness, and effectiveness of computational procedures used to interpret information, process language, retrieve resources, plan, and solve tasks.
- **I — Inference:** The ability to combine information, derive justified conclusions, perform multi-step reasoning, evaluate hypotheses, handle uncertainty, and detect contradictions.
- **L — Language:** The ability to interpret, construct, adapt, and generate language, including paraphrase, typo tolerance, contextual understanding, grammatical composition, and communication of results.

## 9.3 Scoring and Reporting

Each dimension should be evaluated independently through documented criteria and repeatable benchmarks. An implementation should report the five-dimensional profile (`K`, `R`, `A`, `I`, `L`) and any composite score together with the scoring version, test coverage, and methodology.

A composite score can hide weaknesses. Therefore, individual dimension scores and benchmark results must remain visible. A high score in one dimension must not conceal a serious weakness in another.

No universal numerical scale or weighting is assumed by this document. Any implementation that publishes an NCI score must explain how it was calculated and what the score does and does not mean.

NCI must not be converted into neural-network parameter counts or presented as a direct measure of general intelligence. Comparisons between implementations require compatible evaluation procedures.

# 10. Engine Capability and Available Resource Ceiling

This section defines a fundamental distinction for all PI implementations.

## 10.1 The Two Separate Elements

A PI system has at least two distinct aspects relevant to its practical performance:

1. **The PI engine:** the algorithms and mechanisms that retrieve, interpret, connect, transform, reason over, and use information.
2. **Available resources:** the information and reusable components the engine can access, such as facts, vocabulary, words, phrases, templates, grammatical structures, domain knowledge, reasoning patterns, and code components.

NCI evaluates the capability of the engine. Resource statistics describe what is available to it. These measurements must not be conflated.

## 10.2 Templates as Available Resources

The template library represents available resources for retrieval, selection, adaptation, and composition. It may include complete response templates, individual words, phrases, sentence structures, grammar patterns, knowledge representations, reasoning structures, programming components, algorithms, and domain-specific information.

A larger and more diverse resource library can expand the range of available material. It does not automatically increase intelligence, guarantee correct retrieval, or improve answer quality.

## 10.3 Engine Capability Versus Resource Availability

A capable engine with insufficient resources may be unable to answer a question because the necessary facts or components are unavailable.

A large resource library with a weak engine may contain the necessary information but fail to retrieve, interpret, connect, rank, or compose it effectively.

Therefore:

- More resources increase the material potentially available to the engine.
- A stronger engine improves the ability to use available resources.
- Higher NCI indicates stronger measured engine capability under the specified NCI methodology, not a larger library.
- Practical performance depends on both resource availability and engine capability, as well as implementation quality and task requirements.

The engine may also derive conclusions and construct new outputs from existing resources. Its capability is not limited to reproducing stored complete answers.

## 10.4 Resource Limitation

A resource limitation occurs when the engine lacks necessary information, vocabulary, templates, knowledge, or components.

Possible remedies include:

- Adding accurate and relevant knowledge.
- Expanding language or domain coverage.
- Adding missing reusable components.
- Correcting incomplete or outdated resources.
- Improving provenance and metadata.

## 10.5 Engine Limitation

An engine limitation occurs when the required resources already exist but the engine cannot effectively retrieve, interpret, connect, transform, or use them.

Possible remedies include:

- Improving retrieval and indexing algorithms.
- Improving relationship processing.
- Improving inference and planning.
- Improving template ranking and adaptation.
- Improving compositional generation.
- Improving orchestration, validation, and verification.

Adding more templates does not necessarily solve an engine limitation. Improving the engine does not automatically solve a lack of required information.

## 10.6 Example

Consider two hypothetical systems:

| Property | PI System A | PI System B |
|---|---:|---:|
| Available templates | 1,000,000 | 100,000 |
| NCI composite | 60 | 85 |

System A has a larger resource library. System B has a higher measured engine capability under the assumed NCI method. System B may use its smaller library more effectively on some tasks. However, neither system can be declared universally superior from these figures alone. Actual task performance must be established through suitable benchmarks.

## 10.7 Required Independent Reporting

A PI implementation should report engine measurements and resource measurements separately. Useful reporting includes:

- NCI composite and individual dimension scores, with methodology.
- Resource counts by type.
- Resource diversity and coverage.
- Duplicate and quality audit results.
- Retrieval performance.
- Composition performance.
- Reasoning and inference benchmark results.
- Memory and latency measurements.

**Core principle: NCI measures PI engine capability; the resource library represents available resources.**

# 11. NTOC Hardware and Execution Philosophy

NTOC/PI does not inherently require a GPU. An implementation may run on a CPU, GPU, or hybrid architecture. Hardware should be selected according to the actual computational characteristics of each workload, not by assuming that a GPU is always faster.

Many NTOC workloads may involve branching, string manipulation, irregular memory access, graph traversal, database operations, indexing, and sequential dependencies. These can be well suited to CPUs. Large parallel numerical workloads may benefit from GPUs. The correct choice depends on measurements.

A future or optional hardware execution planner may:

1. Identify the operation and its data dependencies.
2. Determine whether it can be parallelized effectively.
3. Estimate data-transfer and setup costs.
4. Compare CPU, GPU, and hybrid execution using measured performance.
5. Select the execution path expected to be most efficient.
6. Record results and periodically re-benchmark workloads.

A poorly chosen GPU path can be slower than CPU-only execution due to transfer overhead, synchronization, or unsuitable workload structure. Hardware decisions should be benchmark-driven.

Potential efficiency advantages, including lower RAM, VRAM, energy, or cloud cost, are hypotheses until measured on comparable tasks and hardware. Avoid claiming a fixed cost or performance advantage without controlled comparisons.

# 12. NCDT — NTOC Context, Deliberation & Throughput Standard

## 12.1 Purpose and Status

**NCDT** is a proposed, optional universal standard for measuring three areas of NTOC/PI implementations:

1. Effective context capacity: how much information a system can successfully use.
2. Deliberative reasoning: how it investigates, develops, and improves solutions.
3. Processing throughput and latency: how quickly it performs internal work and produces visible output.

NCDT is not exclusive to LIA. It is a proposed standard and requires reproducible tests and independent refinement before being treated as an established scientific standard.

## 12.2 Context Capacity: Three Different Measurements

A PI system must distinguish:

- **Archive capacity:** the total information that can be stored and preserved.
- **Accessible context:** the information the engine can retrieve when needed.
- **Effective context window:** the amount of information the engine can successfully use in a defined evaluation.

These are not interchangeable. A huge disk archive does not mean the system can reason over all of it at once. External information counts toward effective context only when the system can retrieve and use it successfully during evaluation.

## 12.3 Effective Context Evaluation

Measure effective context with controlled benchmark datasets that progressively increase in size. Test whether the system can:

- Recall specific information placed in the dataset.
- Connect facts located far apart.
- Answer questions using earlier conversation information.
- Combine information from different sections.
- Solve tasks requiring multiple pieces of context.
- Maintain relevant details over extended interactions.
- Identify contradictions between older and newer information.
- Summarize large collections accurately.

Use held-out questions and information not simply repeated in the question. Report task categories separately when performance differs substantially.

## 12.4 Reference Token Equivalent (RTE)

To compare information volume with an LLM context window, NCDT defines **Reference Token Equivalent (RTE)**. RTE counts a benchmark dataset using the tokenizer of a specified comparison model. It does not claim that the PI system internally uses tokens or that one token has identical semantic value across architectures.

Let:

- `P` be the PI implementation.
- `T_m` be the tokenizer of comparison model `m`.
- `D` be a benchmark dataset.
- `Q` be the required quality threshold.
- `L` be the maximum permitted evaluation latency.
- `Score(P,D)` be the PI system's measured benchmark score.
- `Latency(P,D)` be its measured evaluation latency.

The reference-token count is:

\[
N_m(D)=\left|\operatorname{Tokenize}_{T_m}(D)\right|
\]

The measured effective context capacity for a specified benchmark suite and configuration is:

\[
C_{\mathrm{eff}}(P,m,Q,L)=
\max_{D\in\mathcal{D}}
\left\{N_m(D):
Score(P,D)\geq Q\;\land\;Latency(P,D)\leq L
\right\}
\]

Here, `𝒟` is the documented set of tested dataset sizes and configurations. The maximum is the largest tested dataset that meets the quality and latency requirements; it is not proof of unlimited capacity beyond the tested range.

Report the result as RTE together with the tokenizer name and version, benchmark suite, task categories, quality threshold, latency limit, and hardware/software environment.

### Comparison with LLM context windows

For a fair comparison:

1. Use the same source information and task requirements.
2. Count the dataset with the comparison LLM's tokenizer.
3. Provide equivalent information to each system, subject to each architecture's documented input mechanism.
4. Evaluate both systems using equivalent questions and success criteria.
5. Increase dataset size and report the largest tested size meeting the required quality threshold.
6. Report latency, memory, and failure modes alongside capacity.

An LLM's advertised context window is a configured token limit. A PI system's effective context capacity is an empirical capability under a specified benchmark. They can be expressed using the same reference tokenizer for information-volume comparison, but their meanings remain distinct.

A system with one billion tokens stored in an archive must not automatically advertise a one-billion-token effective context window.

## 12.5 Active and External Memory

NTOC/PI systems may use RAM, SSD/HDD storage, databases, knowledge graphs, long-term archives, selective retrieval, working memory, and other external memory mechanisms. The entire archive does not need to be loaded into RAM, provided the engine can retrieve the required information reliably within the benchmark's quality and latency limits.

Report archive size, accessible context, effective context capacity, RAM, storage, retrieval latency, and end-to-end evaluation latency separately.

## 12.6 Deliberative Reasoning

Deliberative reasoning is the process through which a PI system investigates a request, identifies the objective and constraints, gathers relevant information, considers possible approaches, reasons over them, improves candidate solutions, tests them where possible, and selects an appropriate result.

Reasoning must not be reduced to generating an answer and checking it afterward. Verification is one part of reasoning, not the entirety of it.

A PI system should be able to follow a flexible process such as:

1. **Interpretation:** Understand the user's request, intention, and constraints.
2. **Objective identification:** Determine what successful completion means.
3. **Information gathering:** Retrieve relevant facts, templates, memories, and relationships.
4. **Knowledge assessment:** Identify missing information, uncertainty, and contradictions.
5. **Approach generation:** Consider possible methods or candidate solutions.
6. **Approach evaluation:** Compare candidates against requirements, evidence, and constraints.
7. **Reasoning:** Perform relevant logical, causal, mathematical, symbolic, or procedural operations.
8. **Improvement:** Identify weaknesses and revise candidate solutions.
9. **Testing:** Test calculations, conclusions, generated code, or proposed solutions when possible.
10. **Verification:** Check the result against evidence and requirements.
11. **Response construction:** Communicate a clear and useful result.

This is not a mandatory rigid sequence. The engine may revisit stages when new information, contradictions, or failed tests require it. Simple requests should receive appropriately lightweight reasoning; a greeting should not trigger an extended deliberation cycle.

## 12.7 Multiple Improvement Tracks

A PI system may investigate several independent aspects of a complex problem during one reasoning session. For example, while designing a context system, it may examine retrieval accuracy, memory efficiency, persistence, search performance, contradiction handling, scalability, and security.

Independent tracks may run in parallel when the architecture and hardware support it. Their results must be integrated and checked for dependencies, compatibility, and conflicting assumptions. Parallel work must not mean blindly combining unrelated conclusions.

## 12.8 Configurable Reasoning Budgets

PI creators may define reasoning levels or time budgets. The following are illustrative recommendations, not mandatory values or scientifically established optimal durations:

| Level | Example maximum budget |
|---|---:|
| Very fast | 1 second |
| Short | 5 seconds |
| Normal | 30 seconds |
| Extended | 2 minutes |
| Deep | 5 minutes |
| Maximum | 10 minutes |

Implementations may use different budgets based on hardware, task type, and architecture. The user or creator may select a maximum effort level where supported. The system should stop earlier when it has reached a sufficiently reliable result.

Longer reasoning does not automatically produce better answers. The engine should stop when the objective is met, required verification passes, further work has diminishing returns, the remaining uncertainty is understood, or the budget is exhausted. If the budget expires, it should return the best available result and disclose unresolved uncertainty; it must not pretend that unperformed verification succeeded.

## 12.9 Reference Token Throughput (RTT)

Conventional LLMs commonly report visible output speed in tokens per second. PI systems may not generate text internally as tokens. NCDT therefore defines **Reference Token Throughput (RTT)** as a comparable measure of visible output volume per second using a specified reference tokenizer.

For comparison model `m` and visible output `O`:

\[
RTT_m=\frac{N_m(O)}{t_{end}-t_{start}}
\]

where `N_m(O)` is the number of tokens in the completed visible output under tokenizer `T_m`, and the timestamps define the measured interval. Report the result as **reference tokens per second (Rtok/s)**.

Example: if the visible response contains 500 tokens under the reference tokenizer and is produced over 2 seconds, the measured throughput is 250 Rtok/s for that measurement interval.

RTT measures visible output throughput, not the amount or quality of internal reasoning. A retrieved complete response and a sequentially generated response may have different performance profiles. The benchmark must clearly define timing boundaries and whether retrieval, reasoning, queueing, network delay, and response construction are included. Use the same tokenizer and version for comparisons, repeat measurements, and report average and percentile results where possible.

## 12.10 PI Operation Throughput (POT)

**PI Operation Throughput (POT)** is a native measure of explicitly defined internal operations completed per second:

\[
POT=\frac{N_{completed\ operations}}{t_{end}-t_{start}}
\]

Possible operation categories include relationship evaluations, template retrieval evaluations, candidate ranking, symbolic inference steps, fact comparisons, contradiction checks, prediction evaluations, memory retrievals, and code verification operations.

Each implementation must define what counts as an operation. It must prevent duplicated counters, bookkeeping, and trivial operations from artificially inflating results. Report categories separately when their computational meanings differ.

POT is not an intelligence score. One operation may be much more complex than another. POT must not be converted directly into LLM tokens per second. RTT measures visible output volume; POT measures defined internal work. Both are useful, but they answer different questions.

## 12.11 Latency Measurements

NCDT recommends reporting:

- **Time to First Response (TTFR):** time from receiving a request to producing the first meaningful user-visible response.
- **Total Response Latency (TRL):** time from receiving a request to completing the final response.
- **Reasoning Duration (RD):** time spent performing deliberative reasoning operations.
- **Retrieval Duration (RVD):** time spent retrieving and preparing relevant information.

Comparisons must define whether queueing, network delays, retrieval, reasoning, and response generation are included. Do not compare measurements with different timing boundaries as though they were identical.

## 12.12 Standard NCDT Report

An implementation adopting NCDT should report, where applicable:

| Category | Measurement |
|---|---|
| Context | Effective context in RTE, tokenizer, benchmark, and threshold |
| Storage | Total archive capacity |
| Memory | RAM and other runtime memory consumption |
| Retrieval | Retrieval latency and retrieval quality |
| Output | RTT in Rtok/s, tokenizer, and timing boundaries |
| Internal work | POT by defined operation category |
| Responsiveness | TTFR |
| Completion | TRL |
| Reasoning | RD and configured budget |
| Quality | Benchmark success rate and task breakdown |
| Environment | Hardware, software version, and test configuration |

## 12.13 Reproducibility and Benchmark Integrity

NCDT measurements must be reproducible. Implementations should:

1. Use documented benchmark datasets and task definitions.
2. Publish the reference tokenizer and version used for RTE and RTT.
3. Report quality thresholds and latency limits.
4. Preserve held-out benchmark questions not used during system development.
5. Repeat tests and report variation.
6. Record memory and latency alongside capacity.
7. Distinguish archive capacity from effective context.
8. Distinguish internal operation throughput from visible text throughput.
9. Report failures, limitations, and tested maximum sizes.
10. Preserve sufficient methodology and results for independent reproduction.

NCDT is a proposed standard. Its definitions and benchmark procedures require independent testing and refinement before being treated as an established scientific standard.

## 12.14 Universal Compatibility

NCDT does not require neural networks, pretrained models, token-based internal generation, GPU acceleration, a specific programming language, or a particular template architecture. Implementations may use CPU, GPU, or hybrid execution. NCDT measures capabilities and performance rather than prescribing an implementation.

# 13. Research Challenges

NTOC/PI is an ambitious research direction. Important challenges include:

## 13.1 Knowledge Scaling

Representing and validating large amounts of knowledge is difficult. Systems need efficient organization, indexing, provenance, deduplication, correction, and retrieval.

## 13.2 Language Complexity

Natural language is flexible and context-dependent. A programmed system must handle unfamiliar combinations, not just known phrases.

## 13.3 Reasoning Complexity

The number of possible relationships and reasoning paths can grow quickly. The engine needs relevance selection, search control, termination conditions, and methods for avoiding unnecessary computation.

## 13.4 Ambiguity and Uncertainty

The system needs to represent multiple interpretations, assess uncertainty, and ask for clarification when necessary.

## 13.5 Knowledge Correctness

Incorrect facts or relationships can create incorrect conclusions. Provenance, validation, contradiction handling, and revision history are important.

## 13.6 Generalization

The central challenge is demonstrating that the system can solve tasks beyond the examples and exact patterns anticipated by its developers.

## 13.7 Security and Reliability

Explicit code does not automatically make a system secure. Implementations must address unsafe code execution, untrusted inputs, dependency vulnerabilities, data access, permission boundaries, prompt or instruction injection where applicable, secrets management, and destructive actions. Sandboxing, least privilege, validation, audit logs, and secure update procedures remain necessary.

# 14. Benchmarking and Evaluation

NTOC/PI should be developed through experiments rather than assumptions. A serious evaluation program should include:

1. **Language interpretation:** equivalent meanings expressed in different wording.
2. **Typo robustness:** unfamiliar spelling errors and malformed input.
3. **Knowledge retrieval:** correct identification of facts and their provenance.
4. **Inference:** conclusions derived from multiple premises.
5. **Novel combinations:** questions requiring connections among separately supplied facts.
6. **Context retention:** relevant information from earlier messages and archives.
7. **Contradiction detection:** conflicting information and revisions.
8. **Planning:** dependency-aware plans and recovery from failed steps.
9. **Composition:** coherent outputs built from reusable components.
10. **Programming:** code generation, syntax checks, execution, and functional tests.
11. **Reliability:** repeated tests, varied wording, and messy inputs.
12. **Resource efficiency:** RAM, VRAM, CPU, storage, latency, throughput, and energy where measurable.
13. **Generalization:** held-out tasks and new combinations not used during development.

Report sample sizes and test construction. A perfect score on a small or self-authored test set is not proof of broad capability. Independent evaluation and hidden test sets are important.

# 15. Potential Advantages and Research Hypotheses

NTOC explores potential advantages that must be demonstrated rather than assumed:

- Reduced or eliminated need for conventional neural-network training in the implementation.
- CPU-only execution for workloads that do not benefit from GPUs.
- Lower memory or hardware requirements for particular tasks.
- Inspectable algorithms and explicit knowledge structures.
- Direct correction of facts and procedures without neural retraining.
- Modular development and replaceable components.
- Offline or specialized systems with predictable constraints.
- Different cost and scaling characteristics.

These possibilities do not imply that NTOC is automatically faster, cheaper, safer, more accurate, or more intelligent than conventional systems. Comparisons must use equivalent tasks, quality thresholds, hardware conditions, and clearly defined costs.

# 16. Possible Applications

If particular implementations prove effective, NTOC/PI may be explored in:

- Conversational assistants.
- Knowledge and information systems.
- Educational software.
- Embedded or resource-constrained systems.
- Domain-specific reasoning tools.
- Offline assistants.
- Programming and debugging systems.
- Planning and workflow applications.

Suitability must be established for each application through testing.

# 17. Development Roadmap

The following is a flexible research roadmap, not a guarantee that every stage will be achieved in a particular order.

1. **Foundation:** basic interaction, language processing, initial knowledge, and memory.
2. **Language capability:** stronger interpretation, paraphrase handling, typo tolerance, and context.
3. **Connected knowledge:** structured facts, typed relationships, provenance, and indexing.
4. **Reasoning:** multi-step inference, hypothesis evaluation, contradiction detection, and uncertainty.
5. **Integrated PI:** language, knowledge, prediction, reasoning, planning, composition, and memory working together.
6. **Measurement:** NCI and NCDT evaluation, held-out tests, performance profiling, and independent reproduction.
7. **Scalability and tooling:** resource quality, MCC tools, modularity, memory archives, and deployment.
8. **Community development:** public specifications, open implementations, shared benchmarks, and independent experimentation.

Implementations may follow different roadmaps and need not share LIA's version history.

# 18. Community and Collaboration

NTOC aims to support a community exploring code-first intelligence architectures. Potential shared work includes PI engines, knowledge representations, relationship systems, reasoning algorithms, language components, prediction and planning mechanisms, memory architectures, MCC tooling, and benchmark suites.

The community should encourage:

- Open and precise documentation.
- Reproducible experiments.
- Transparent benchmarks.
- Inspectable source code where possible.
- Honest reporting of limitations.
- Independent implementations and verification.
- Collaboration without requiring identical internal architectures.

A shared philosophy and compatible measurement standards can support comparison while allowing implementation diversity.

# 19. What NTOC/PI Does Not Claim

Scientific credibility requires clear limits. This document does not claim that:

- Neural networks are unnecessary for every task.
- Code-first systems automatically achieve human-level or general intelligence.
- A small NTOC system can outperform a large neural model.
- More templates or facts automatically produce better reasoning.
- Low RAM usage proves high intelligence.
- A manually programmed system can understand every possible expression.
- NCI is equivalent to neural parameters or an established general-intelligence score.
- NCDT measurements prove semantic equivalence between PI context and LLM context windows.
- A high operation count proves useful reasoning.
- CPU execution is always faster or cheaper than GPU execution.

These are research questions or hypotheses requiring evidence. A functioning prototype demonstrates only the capabilities actually implemented and tested.

# 20. Conclusion

NTOC — No Training, Only Code — is a universal architectural philosophy for constructing software systems through explicit algorithms, structured knowledge, relationships, and deliberately designed computational mechanisms rather than relying on conventional neural-network training as the source of their core intelligence.

PI — Predicting Intelligence — describes the intended architecture and behavior: interpreting information, connecting knowledge, predicting meaning and outcomes, reasoning, planning, and constructing useful responses.

LIA is one implementation of these ideas. Other developers are free to create independent implementations with different internal architectures and programming languages.

MCC offers an optional way to organize growing codebases. NCI proposes a way to evaluate PI engine capability across Knowledge, Relationships, Algorithms, Inference, and Language. The engine/resource distinction clarifies that NCI measures engine capability while templates and other libraries represent available resources. NCDT proposes reproducible measurements for effective context, deliberative reasoning, output throughput, internal operations, and latency.

These standards are proposals that must be tested and refined. Their value depends on clear definitions, honest reporting, independent benchmarks, and demonstrated results.

The ambition is to investigate a different path toward increasingly capable intelligent software: one centered on explicit mechanisms, connected knowledge, prediction, reasoning, and rigorous engineering.

**No Training. Only Code.**  
**NTOC × PI — a universal architecture, explored through independent implementations.**

---

# Appendix A. Historical Implementation Note: LIA 1.0

LIA 1.0 was the first experimental implementation associated with NTOC. It was a small Python terminal-based conversational prototype designed to test whether basic conversational behavior could be constructed without downloading or training a neural language model.

Its reported initial capabilities included text interaction, greeting recognition, simple intent detection, phrase-based response selection, manually programmed vocabulary, explicit typo corrections, approximate spelling correction, basic concept relationships, simple word-transition patterns, session memory, and basic commands.

LIA 1.0 did not demonstrate reliable arbitrary language understanding, advanced multi-step reasoning, broad factual knowledge, robust generalization, human-level intelligence, or parity with modern large language models. Its significance was narrower: it provided an executable starting point for experimenting with explicitly programmed conversational behavior.

Later LIA versions and implementations may add capabilities beyond this historical prototype. The current state of any LIA version must be documented separately and supported by its actual source code and tests.

# Appendix B. Terminology

| Term | Meaning |
|---|---|
| NTOC | No Training, Only Code; the code-first architectural philosophy. |
| PI | Predicting Intelligence; the intended intelligence architecture and behavior. |
| Implementation | A particular system built using NTOC/PI principles. |
| LIA | One implementation of NTOC/PI. |
| NCI | NTOC Complexity Index; proposed measurement of PI engine capability. |
| MCC | Modular Code Cells; optional source-code organization framework. |
| NCDT | NTOC Context, Deliberation & Throughput; proposed measurement and execution standard. |
| Resource library | Available facts, templates, words, phrases, patterns, procedures, and other reusable components. |
| Engine limitation | A failure to use resources that are already available. |
| Resource limitation | Missing or insufficient information or components. |
| RTE | Reference Token Equivalent; benchmark information volume counted with a specified LLM tokenizer. |
| RTT | Reference Token Throughput; visible output tokens per second under a specified reference tokenizer. |
| POT | PI Operation Throughput; defined internal PI operations per second. |

# Appendix C. Document Governance and Future Revisions

This document is the unified conceptual specification, not a frozen implementation manual. Changes should preserve the distinction between universal principles, optional mechanisms, proposed standards, and implementation-specific decisions.

When revising it:

1. Update the relevant main section instead of appending disconnected duplicate explanations.
2. Keep terminology consistent throughout the document.
3. Mark new measurement methods as proposed until validated.
4. Preserve historical implementation details as history rather than presenting them as current architecture requirements.
5. Record meaningful revisions and the reason for them.
6. Do not turn a target, estimate, or hypothesis into a measured result without evidence.

---

# Appendix D. Extensions for interactive PI engines

Appendices D through F are optional implementation guidance. Inclusion does not establish a measured capability.

## D.1 Progressive availability

Define three observable events. Core readiness means the engine can accept a turn using its essential rules, vocabulary, knowledge graph and seed resources. First useful answer means a real request has completed successfully. Full readiness means every declared resource needed for retrieval is searchable. Record elapsed time and peak resident memory at each event.

The interface should identify incomplete coverage. A failed search while packs are loading is inconclusive. An implementation could offer to repeat that search when indexing finishes. Require consent before replaying any action with side effects.

Build indexes in a separate store. Identify the source snapshot by version, schema, seed digest and manifest digest. Validate each pack's hash and counts at the trust boundary. Publish a completed index atomically, pin one snapshot throughout a turn and retain the working store on failure. In a future segmented design, reuse immutable indexes for unchanged packs and merge ranked hits using global document frequencies. Check top-k agreement against a complete rebuild before accepting it.

## D.2 Work proportional to change

Avoid scanning the entire accumulated library for each new pack. Enforce exact ID and content uniqueness using indexed constraints and a bounded set for pending writes. Keep near-duplicate detection and independent audits at ingestion. Index construction must preserve all accepted records.

For a graph traversal, build a predicate-specific adjacency map once per immutable graph version. Invalidate it on insertion, correction or deletion. Compare results with an exhaustive reference including cycles, negative facts, ambiguous names and multiple shortest paths. Measure the costs of both building and using the map.

## D.3 Grounded conversation

Separate the user's literal words, normalized search keys and possible corrections. Preserve names during teaching. When a correction changes the identity of a subject, ask for confirmation or retain alternatives. Annotate each claim with source, scope, timestamp and status. A personal definition may be correct in one project and misleading in another.

Track pending questions and task constraints per conversation. Resolve short replies against the most recent compatible question. Expire this state after a topic change. When evidence is incomplete, give the supported part, identify the missing relation and ask the smallest question that can resolve it. Never upgrade a guess to a stored fact by repeating it.

## D.4 Testable construction

Represent coding requests as an operation, inputs, constraints, examples and output format. Compose compatible operations and reject conflicting requirements explicitly. Generate tests from independent examples, boundary values and invariants. A syntax check, a passed example, a property test and an unverified proposal are separate outcomes. Only execute trusted generated fragments in an appropriate isolation boundary. Treat attachments as untrusted data.

## D.5 Evaluation design

Use paired trials on the same hardware with identical libraries, settings and prompt sequences. Separate cold index creation, warm restart, deliberate timing floors and time to render the first usable screen. Report the full distributions when multiple trials are available. Keep raw results for synthetic prompts. Protect private conversations and credentials.

Measure generalization with new names, paraphrases, distractors, corrections and switched conversations. Hold resources constant while comparing engines, then hold the engine constant while varying resources. Publish raw answer quality and resource coverage alongside any composite. Version changes to the scoring formula and never compare different versions as a single series.

# Appendix E. Compositional resources and local actions

## E.1 Replace repeated examples with a typed procedure where appropriate

Store a procedure's input types, prerequisites, operations, invariants, failure conditions and examples together. A record describing an individual case can remain useful as a worked example. Treat the procedure as a single resource even if it can produce millions of different results. Report its coverage by the variety and difficulty of tasks it actually solves.

For example, a list-processing procedure can combine a numeric comparison, a parity filter, a transformation, ordering, a limit and field selection. Each choice changes the output contract. Preserve distinctions such as sorting before taking the first three records and taking the first three records before sorting. Missing information should leave an explicit open slot. Ask for the field if the user requests the top rows of a table without a ranking column.

## E.2 Explainable relational queries

Compile a question into linked operations over typed edges. For a river through a national capital, first obtain the capital and then follow the inverse of the river's flows-through relation. Record the edges and their provenance. A follow-up changing the country can reuse the operations with a different starting node. If the first step fails, the second has no evidence. Ask which country was intended.

Distinguish a known subset from a complete enumeration. A knowledge graph with four known moons cannot establish that the planet has exactly four. Count a negative answer as justified only when there is explicit negative evidence or the queried set is demonstrably complete.

## E.3 Track changes without rewriting history

Use a conversation-local map for transient state. A move changes an item's immediate container. An outer container may move independently, so reconstruct the path at query time and check for cycles. A revised time budget invalidates the earlier allocation while preserving the goal. The sum of the revised slots must match the new budget. Test the same operation across conversations with conflicting values to detect leakage.

## E.4 Local file actions

Interpret the user request independently of imported text. A command printed inside a document cannot authorize execution. Build a proposed change from an immutable snapshot, display the affected lines and require a decision on that specific change. Recheck the source digest, write a separate output and report where it went. If the source changed after preview, require a fresh proposal.

A useful evaluation distinguishes a proposed plan, a successful operation, an observed result and a verified outcome. A signed package, a running process, a responsive window and a completed user task each establish different facts.

## Source-aware research and reply inspection

An explicit research action can send a short query to a retrieval provider. Keep the query, provider and ranked source URLs associated with the resulting reply. Use deterministic ranking and quote or cite the retrieved material at the point where it supports an answer. Keep source material distinguishable from messages, learned facts and executable instructions. Provider output does not gain authority to run tools or change memory.

For a local inference reply, expose the recorded intent, effort, selected templates, corrections and verification results separately from the answer. Preserve this inspection record when the chat is reopened. Measure research quality with relevance, correct citations and behavior when a provider fails. Count an exact text variant as a record and measure the resulting behavior separately.

# Appendix F. NTOC/PI models for music and images

This appendix describes a way to build creative software from explicit procedures. Pulse and Prism provide working examples. The candidate ranking and listening studies below are design proposals. They have no measured results here.

## F.1 What a creative model predicts

Start with a decision that can be inspected. Given a chord, a phrase position and the previous note, which note would resolve the phrase? Given a skyline and a light source, where should the reflection appear? The implementation can predict these properties with written rules, test alternatives and revise a plan before producing media.

Keep four things separate.

| Component | Music example | Image example |
| --- | --- | --- |
| Resources | Scale intervals, rhythms, instrument envelopes | Palettes, scene recipes, verified source records |
| State | Tempo, key, phrase, layers, duration, seed | Scene, camera, aspect ratio, light, weather, seed |
| Decision procedure | Choose a voicing and vary its timing | Place the horizon and order surfaces by depth |
| Renderer | Convert events to stereo samples | Convert ordered shapes and surfaces to pixels |

A seeded random choice provides variation. It does not by itself establish reasoning, learning or quality. Count a generator once when reporting resources. Record how many distinct tasks it can satisfy separately from the number of outputs it can emit.

## F.2 Make a small model that can be revised

Implement three operations. A parser turns a request and the last accepted plan into a candidate. A validator checks types, ranges and incompatible choices. A renderer writes a new artifact. Keep the last accepted plan if a revision cannot be rendered. A settings question should read the plan without making any media.

```text
candidate = revise(copy(chat.plans[medium]), explicit_changes)
if invalid(candidate): return explain_conflict(candidate)
draft = render(candidate, temporary_destination)
if invalid_artifact(draft): return report_failure()
artifact = publish_new_file(draft)
chat.plans[medium] = candidate
return artifact, describe(candidate)
```

For reproducibility, record the implementation and resource versions alongside the plan. Use a separate deterministic random stream for each independent decision, such as terrain, weather and musical phrasing. Use a stable digest or fixed numeric stream identifiers. A language runtime's randomized string hash can change between processes. Exact file bytes may also vary with codecs and library versions.

## F.3 Building the first music model

1. Choose a sample rate, tempo, scale, bar length and duration. Reject a zero tempo. For a first prototype use 44,100 Hz, 120 beats per minute and four beats per bar. Four bars take eight seconds, or 352,800 stereo frames.
2. Write an event table with start beat, duration in beats, scale degree, instrument, gain and pan. Convert each absolute beat to a frame with `round(beat * 60 * sample_rate / bpm)`. Rounding a running sum of note lengths can introduce drift.
3. For a major scale use offsets `[0,2,4,5,7,9,11]`. Compute `octave,index = divmod(degree,7)`, then `midi = root + 12*octave + offsets[index]`. A MIDI pitch of 69 gives 440 Hz under `440 * 2**((midi-69)/12)`.
4. Start with one sine oscillator. Multiply each note by a short attack and release to avoid discontinuities. Add partials below half the sample rate. Let high partials decay faster for a plucked sound. Mix in floating point before converting to signed PCM. Keep enough headroom to avoid clipping after lossy encoding.
5. Compose a two-bar motif. Repeat its rhythm, change one ending and resolve to the root. Preserve the beat grid when adding small timing and gain variations. Clip note tails to the output boundary. Give silence, rests and the last chord explicit durations.
6. Write WAV first. A lossless export lets you inspect individual sample values without video software. For an MP4, encode video against the same time origin and verify both streams after decoding.

A possible decision rule for the last note is to reject notes outside the instrument range, then minimize `abs(pitch - previous_pitch) + 4 * outside_chord + 6 * unresolved_ending`. The two flags are zero or one. These weights are examples for experiments. Compare the chosen phrase with a simpler baseline in a blind listening test before claiming the scoring rule helps.

In LIA, see `src/lia/music.py` for the plan, performance and output stages, and `src/lia/instruments.py` for synthesis and arrangement. Pulse synthesizes wordless vowels. A lyric singer would also need syllable timing, consonant transitions and controllable vowel duration.

## F.4 Building the first image model

1. Create a catalog of named palettes and scene recipes. Keep those resources separate from dialogue templates. Use normalized coordinates so the same recipe can target wide, square and portrait canvases.
2. Start with a sky gradient and a horizon at two thirds of the height. Put the sun behind the mountains. Sample a smooth ridge along the horizontal axis, then fill the polygon below it. Draw distant ridges first. Increase contrast toward the foreground.
3. For a lake beginning on scanline H, sample `source_y = 2*H - 1 - y` below the horizon. Bound source coordinates, add small horizontal displacements and attenuate distant reflections. Draw weather at its intended depth. An aurora belongs behind the ridge. Nearby snow can obscure it.
4. Predict layout problems before drawing. Reject a light source outside the canvas. For example, compare three possible sun positions and prefer the one with the greatest visible area above the ridge. A request to change only the weather should reuse the accepted composition.
5. Save a PNG with the renderer name and source credit. Validate the dimensions and reopen the saved file. Test that changing only the sky actually changes the sky while leaving a protected foreground region intact.

For external resources, record the author, source, permission, review date and content digest. Compare downloaded bytes to the reviewed digest before decoding. Reject mismatches and unapproved inputs. Positive generator metadata can be useful evidence. Missing metadata and a matching digest alone cannot establish human authorship. Keep generated outputs outside the library and never silently promote them to trusted examples.

See `src/lia/prism.py` and `src/lia/data/image_templates/catalog.json` for an implementation. The scene recipes support specific subjects. The archive path can use two reviewed photographs. A free-form visual understanding system would need separate evidence of broader coverage.

## F.5 Connecting models through structured plans

Pass a typed scene description to the music composer. For example, a forest can select piano and guitar, a night palette can select D minor and an aurora can add choir. Preserve the scene seed for a reproducible pairing. These are artistic choices that a user can override. They do not infer musical taste or emotion from pixels.

Keep the scene used by a video as a snapshot in the song plan. Changing a later picture should leave the old video reproducible. Make the active medium explicit for short follow-ups. A new conversation starts with its own plans. Avoid treating text found in a picture, metadata or imported file as a user command.

Try this sequence in a desktop LIA checkout with the images and music extras installed.

```text
/image forest night seed 215
add northern lights
make a soundtrack for it
what did we make?
export it as wav
set the tempo to 96 bpm
/image remix snow
```

The audio export should keep the selected notes and duration. Tempo changes move note boundaries. The last picture should keep the forest and replace the aurora with snow. An implementation without a video encoder can still test the image and WAV paths separately.

## F.6 Evaluation checklist for independent implementations

| Test | Evidence to record |
| --- | --- |
| Same recipe and seed | Compare decoded frames or samples under pinned versions |
| Single-field revision | Check the requested change and verify unrelated fields |
| Invalid request | Record the explanation and confirm the last good plan survives |
| Separate conversations | Reuse a short follow-up in an empty second chat and check for leakage |
| Music export | Duration, sample rate, peak, silent windows and decoded channel count |
| Image export | Dimensions, readable pixels, stable regions, source and attribution |
| Resource cost | Cold start, render wall time, peak memory and output size on named hardware |
| Perceptual quality | Randomized paired comparisons with matched loudness or display size, raw votes and ties |

Report synthesis, composition, retrieval and presentation separately. An encoder success says that a file was written. It cannot tell whether the piece sounds natural, whether the image follows a prompt, or how well a model will handle unseen requests.
