"""NCI — NTOC Complexity Index (NTOC.md section 22).

MCC cell: CELL-012 (NCI)
NCI profiles an NTOC system on five dimensions, each 0-100:
K Knowledge, R Relationships, A Algorithms, I Inference, L Language.
It is a proposed measurement framework, not an established standard.
Formulas use log scales for counts (so raw volume alone cannot max a
dimension) and measured evaluation accuracy where capability is claimed.
The composite is the geometric mean, which penalizes imbalance instead of
hiding a weak dimension behind one large number. See docs/NCI.md.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

# Reference scales: the count at which the log term reaches 1.0.
FACT_SCALE = 1_000_000
EDGE_SCALE = 5_000_000
TEMPLATE_SCALE = 7_000_000  # the long-term template objective
ALGORITHM_SCALE = 500
DOMAIN_SCALE = 12
PREDICATE_SCALE = 20
DEPTH_SCALE = 10


def _log_score(count: float, scale: float) -> float:
    if count <= 0:
        return 0.0
    return min(math.log10(1 + count) / math.log10(1 + scale), 1.0)


@dataclass
class NCIInputs:
    fact_count: int
    template_count: int
    template_domains: int
    avg_fact_confidence: float
    relationship_count: int
    predicate_variety: int
    concept_count: int
    algorithm_count: int
    inference_accuracy: float  # 0..1 from evaluation set
    max_chain_depth: int
    language_accuracy: float  # 0..1 from evaluation set


@dataclass
class NCIProfile:
    knowledge: float
    relationships: float
    algorithms: float
    inference: float
    language: float
    composite: float
    inputs: NCIInputs

    def as_dict(self) -> dict:
        data = asdict(self)
        return data

    def describe(self) -> str:
        return (f"NCI profile: K={self.knowledge:.1f} "
                f"R={self.relationships:.1f} A={self.algorithms:.1f} "
                f"I={self.inference:.1f} L={self.language:.1f} "
                f"composite={self.composite:.1f} (geometric mean, 0-100)")


def compute_nci(inputs: NCIInputs) -> NCIProfile:
    """Compute the NCI profile from explicit, measurable inputs."""
    knowledge = 100 * (
        0.55 * _log_score(inputs.fact_count, FACT_SCALE)
        + 0.25 * min(inputs.template_domains / DOMAIN_SCALE, 1.0)
        + 0.20 * max(0.0, min(inputs.avg_fact_confidence, 1.0)))
    density = (inputs.relationship_count / inputs.concept_count
               if inputs.concept_count else 0.0)
    relationships = 100 * (
        0.50 * _log_score(inputs.relationship_count, EDGE_SCALE)
        + 0.30 * min(inputs.predicate_variety / PREDICATE_SCALE, 1.0)
        + 0.20 * min(density / 3.0, 1.0))
    algorithms = 100 * _log_score(inputs.algorithm_count, ALGORITHM_SCALE)
    inference = 100 * (
        0.70 * max(0.0, min(inputs.inference_accuracy, 1.0))
        + 0.30 * min(inputs.max_chain_depth / DEPTH_SCALE, 1.0))
    language = 100 * (
        0.70 * max(0.0, min(inputs.language_accuracy, 1.0))
        + 0.30 * _log_score(inputs.template_count, TEMPLATE_SCALE))
    dimensions = [knowledge, relationships, algorithms, inference, language]
    composite = math.exp(sum(math.log(max(d, 0.01)) for d in dimensions)
                         / len(dimensions))
    return NCIProfile(
        knowledge=round(knowledge, 2), relationships=round(relationships, 2),
        algorithms=round(algorithms, 2), inference=round(inference, 2),
        language=round(language, 2), composite=round(composite, 2),
        inputs=inputs)


def _max_is_a_depth(kb) -> int:
    """Longest is_a chain in the graph (bounded BFS per node)."""
    best = 0
    from .knowledge import normalize_term
    edges = {}
    for fact in kb.facts:
        if fact.predicate == "is_a":
            edges.setdefault(fact.subject, []).append(fact)
    for subject in edges:
        # ancestors() is breadth-first; depth via longest simple path search
        stack = [(subject, 0, frozenset({subject}))]
        while stack:
            node, depth, seen = stack.pop()
            best = max(best, depth)
            if depth >= 15:
                continue
            for fact in edges.get(normalize_term(node), ()):
                if fact.object not in seen:
                    stack.append((fact.object, depth + 1,
                                  seen | {fact.object}))
    return best



# Algorithm registry (run 6, Andrej's A-focus): A was a hardcoded
# count (14) with no inventory behind it. It now counts only named,
# distinct algorithms that actually resolve in the codebase, so the
# A dimension is measured from an auditable registry instead of a
# magic number. Adding a name here without implementing it does not
# raise A: count_algorithms() verifies every entry resolves.
ALGORITHM_REGISTRY = (
    ("tokenizer with elision splitting", "lia.language", "words"),
    ("diacritics normalization", "lia.language", "normalize"),
    ("language detection by markers", "lia.language", "detect_language"),
    ("edit-distance typo correction", "lia.language", "edit_distance"),
    ("intent pattern matching", "lia.language",
     "LanguageProcessor.detect_intent"),
    ("synonym paraphrase normalization", "lia.language", "apply_synonyms"),
    ("Slovak number-word parser", "lia.language",
     "replace_slovak_number_words"),
    ("Spanish number-word parser", "lia.language",
     "replace_spanish_number_words"),
    ("French vigesimal number parser", "lia.language",
     "replace_french_number_words"),
    ("Italian compound number parser", "lia.language",
     "replace_italian_number_words"),
    ("BM25 template retrieval", "lia.templates", "TemplateStore.search"),
    ("purpose-aboutness retrieval", "lia.templates",
     "TemplateStore.by_purpose"),
    ("shingle near-duplicate detection", "lia.templates",
     "TemplateStore.add"),
    ("template component composition", "lia.templates", "compose"),
    ("relevance verification", "lia.templates", "verify_relevance"),
    ("head-concept cleaning", "lia.engine", "clean_concept"),
    ("forward chaining", "lia.reasoning", "Reasoner.forward_chain"),
    ("backward chaining proof", "lia.reasoning", "Reasoner.prove"),
    ("contradiction detection", "lia.reasoning",
     "Reasoner.find_contradictions"),
    ("concept comparison", "lia.reasoning", "Reasoner.compare_concepts"),
    ("proof explanation", "lia.reasoning", "Reasoner.explain"),
    ("effort budgeting LOW/MEDIUM/HIGH", "lia.reasoning",
     "Reasoner.resolve"),
    ("knowledge graph path finding", "lia.knowledge",
     "KnowledgeBase.find_path"),
    ("ancestor closure", "lia.knowledge", "KnowledgeBase.ancestors"),
    ("plan decomposition", "lia.planning", "Planner.decompose"),
    ("plan topological ordering", "lia.planning", "Plan.ordered_steps"),
    ("sequence prediction", "lia.prediction",
     "PredictionEngine.predict_next_number"),
    ("Brier score calibration", "lia.prediction",
     "PredictionEngine.brier_score"),
    ("linear equation solver", "lia.skills", "solve_linear_equation"),
    ("unit conversion graph", "lia.skills", "convert_units"),
    ("safe expression evaluation", "lia.skills", "evaluate_expression"),
    ("code operation detection", "lia.programming", "detect_operation"),
    ("executed code verification", "lia.programming", "verify_function"),
    ("AST code analysis", "lia.programming", "analyze_python"),
    ("NCI profile computation", "lia.nci", "compute_nci"),
    # Run 7: /subagents team + Polish + reactions/pins.
    ("Polish number-word parser", "lia.language",
     "replace_polish_number_words"),
    ("sub-agent team orchestration with budgets", "lia.subagents",
     "SubagentTeam.run"),
    ("retrieval scout sub-agent", "lia.subagents",
     "SubagentTeam.retrieval_scout"),
    ("reasoning checker sub-agent", "lia.subagents",
     "SubagentTeam.reasoning_checker"),
    ("code verifier sub-agent", "lia.subagents",
     "SubagentTeam.code_verifier"),
    ("language helper sub-agent", "lia.subagents",
     "SubagentTeam.language_helper"),
    ("planner sub-agent", "lia.subagents", "SubagentTeam.planner"),
    # Run 8: Portuguese + conversational guard + conservative typo
    # correction + effort gating.
    ("Portuguese number-word parser", "lia.language",
     "replace_portuguese_number_words"),
    ("conservative typo correction", "lia.language",
     "LanguageProcessor.correct_word"),
    # Run 9: Dutch compound number decomposition (vijfentwintig,
    # tweehonderd, tweeduizenddriehonderd).
    ("Dutch compound number parser", "lia.language",
     "replace_dutch_number_words"),
    # Run 9: sticky conversation language, bounded retrieval caches,
    # multi-statement verified code components.
    ("sticky conversation language", "lia.engine",
     "LiaEngine._respond_locked"),
    ("bounded retrieval parse/term cache", "lia.templates",
     "TemplateStore._load"),
    ("multi-statement code components", "lia.programming",
     "generate_function"),
    # Run 10: Russian (first Cyrillic language) — number words with
    # oblique forms, Cyrillic transliteration for keyword matching,
    # and marker-based Cyrillic language discrimination.
    ("Russian number-word parser", "lia.language",
     "replace_russian_number_words"),
    ("Cyrillic transliteration", "lia.language",
     "transliterate_cyrillic"),
    ("Cyrillic language discrimination", "lia.language",
     "_cyrillic_language"),
    # Run 11: Ukrainian + try-to-answer (filler/slang handling,
    # generic verified script, slang meaning store).
    ("Ukrainian number-word parser", "lia.language",
     "replace_ukrainian_number_words"),
    ("slang/filler stripper", "lia.language", "strip_fillers"),
    ("slang meaning lookup", "lia.language", "slang_meaning"),
    ("generic verified script generator", "lia.programming",
     "simple_verified_script"),
    # Run 12 (mega): Hungarian, heavy-typo understanding, whole
    # verified programs, deep reasoning verification, graph
    # analytics. Every entry resolves in code (count_algorithms).
    ("Hungarian compound number parser", "lia.language",
     "replace_hungarian_number_words"),
    ("Hungarian number decomposition", "lia.language",
     "hungarian_number_value"),
    ("Damerau-Levenshtein distance", "lia.language",
     "damerau_levenshtein"),
    ("consonant skeleton matching", "lia.language",
     "consonant_skeleton"),
    ("heavy typo candidate ranking", "lia.language",
     "heavy_typo_candidates"),
    ("code request classifier", "lia.programming",
     "classify_code_request"),
    ("verified calculator generator", "lia.programming",
     "generate_calculator"),
    ("verified guess game generator", "lia.programming",
     "generate_guess_game"),
    ("verified todo CLI generator", "lia.programming",
     "generate_todo_cli"),
    ("verified password generator", "lia.programming",
     "generate_password_generator"),
    ("verified file organizer generator", "lia.programming",
     "generate_file_organizer"),
    ("verified sorting visualizer generator", "lia.programming",
     "generate_sorting_visualizer"),
    ("whole program generator dispatch", "lia.programming",
     "generate_program"),
    ("generated code explainer", "lia.programming",
     "explain_generated_code"),
    ("multi-pass conclusion verifier", "lia.reasoning",
     "Reasoner.verify_conclusion"),
    ("alternative proof paths", "lia.reasoning",
     "Reasoner.alternative_paths"),
    ("analogy finder", "lia.reasoning", "Reasoner.analogy_finder"),
    ("causal chain finder", "lia.reasoning",
     "Reasoner.causal_chain"),
    ("contradiction sweep", "lia.reasoning",
     "Reasoner.contradiction_sweep"),
    ("explanation chain builder", "lia.reasoning",
     "Reasoner.explain_chain"),
    ("predicate index", "lia.knowledge",
     "KnowledgeBase.predicate_index"),
    ("degree centrality", "lia.knowledge",
     "KnowledgeBase.degree_centrality"),
    ("common neighbors", "lia.knowledge",
     "KnowledgeBase.common_neighbors"),
    ("any-predicate shortest path", "lia.knowledge",
     "KnowledgeBase.shortest_path_any"),
    ("connected components", "lia.knowledge",
     "KnowledgeBase.connected_components"),
    ("graph metrics", "lia.knowledge",
     "KnowledgeBase.graph_metrics"),
    ("Hungarian concept mapping", "lia.engine", "hu_name"),
    # Run 13: Romanian.
    ("Romanian number-word parser", "lia.language",
     "replace_romanian_number_words"),
    ("Romanian number decomposition", "lia.language",
     "romanian_number_value"),
    ("Romanian concept mapping", "lia.engine", "ro_name"),
    # Run 12 (mega, integration): retrieval/dedup at 486k scale and
    # app file/project intelligence. Each resolves in code.
    ("interned shingle bulk dedup", "lia.templates",
     "TemplateStore.bulk_add"),
    ("auto sub-agent decision", "lia.subagents", "decide_auto_subagents"),
    # Run 17: Bulgarian + typed-relationship graph algorithms +
    # combined-score typo ranking. Each resolves in code.
    ("Bulgarian number-word parser", "lia.language",
     "replace_bulgarian_number_words"),
    ("Bulgarian number decomposition", "lia.language",
     "bulgarian_number_value"),
    ("Bulgarian concept mapping", "lia.engine", "bg_name"),
    ("directed relationship path finder", "lia.knowledge",
     "KnowledgeBase.relationship_path"),
    ("transitive closure", "lia.knowledge",
     "KnowledgeBase.transitive_closure"),
    ("whole-graph contradiction scan", "lia.knowledge",
     "KnowledgeBase.contradiction_scan"),
    ("combined-score typo candidate ranker", "lia.language",
     "rank_typo_candidates"),
    # Run 18: +30 verified algorithms + Croatian helpers.
    ("Dijkstra shortest paths", "lia.algorithms18", "dijkstra_shortest_paths"),
    ("Kahn topological sort", "lia.algorithms18", "topological_sort_kahn"),
    ("union-find connected components", "lia.algorithms18", "union_find_components"),
    ("breadth-first search levels", "lia.algorithms18", "bfs_levels"),
    ("Levenshtein alignment edit script", "lia.algorithms18", "levenshtein_alignment"),
    ("character n-gram Dice similarity", "lia.algorithms18", "ngram_similarity"),
    ("sentence segmentation", "lia.algorithms18", "split_sentences"),
    ("keyword density", "lia.algorithms18", "keyword_density"),
    ("extended Euclidean algorithm", "lia.algorithms18", "extended_gcd"),
    ("prime sieve of Eratosthenes", "lia.algorithms18", "prime_sieve"),
    ("fraction reduction", "lia.algorithms18", "reduce_fraction"),
    ("matrix multiplication", "lia.algorithms18", "matrix_multiply"),
    ("matrix transpose", "lia.algorithms18", "matrix_transpose"),
    ("matrix determinant (Bareiss)", "lia.algorithms18", "matrix_determinant"),
    ("median computation", "lia.algorithms18", "median_value"),
    ("mode computation", "lia.algorithms18", "mode_values"),
    ("variance and standard deviation", "lia.algorithms18", "variance_stddev"),
    ("percentile interpolation", "lia.algorithms18", "percentile_value"),
    ("compound interest", "lia.algorithms18", "compound_interest"),
    ("quadratic equation solver", "lia.algorithms18", "solve_quadratic"),
    ("binary search", "lia.algorithms18", "binary_search_index"),
    ("quicksort", "lia.algorithms18", "quicksort_values"),
    ("mergesort", "lia.algorithms18", "mergesort_values"),
    ("heap top-k selection", "lia.algorithms18", "top_k_largest"),
    ("run-length encoding", "lia.algorithms18", "run_length_encode"),
    ("Luhn checksum validation", "lia.algorithms18", "luhn_valid"),
    ("ISBN-10/13 validation", "lia.algorithms18", "isbn_valid"),
    ("base conversion", "lia.algorithms18", "convert_base"),
    ("roman numeral parsing", "lia.algorithms18", "parse_roman"),
    ("Zeller weekday congruence", "lia.algorithms18", "weekday_zeller"),
    ("Croatian number-word parser", "lia.croatian", "replace_croatian_number_words"),
    ("Croatian number decomposition", "lia.croatian", "croatian_number_value"),
    ("Croatian concept mapping", "lia.croatian", "hr_name"),
    # Run 19: Serbian helpers + polish/measure (NTOC predict/
    # validate loop, context + speed measurement).
    ("Serbian number-word parser", "lia.serbian",
     "replace_serbian_number_words"),
    ("Serbian number decomposition", "lia.serbian",
     "serbian_number_value"),
    ("Serbian concept mapping", "lia.serbian", "sr_name"),
    ("predict-before-responding interpretations", "lia.polish",
     "predict_interpretations"),
    ("candidate validation engine", "lia.polish",
     "validate_candidate"),
    ("revise/polish loop", "lia.polish", "polish_answer"),
    ("minimum think time enforcement", "lia.polish",
     "enforce_minimum_think"),
    ("context window checker", "lia.measure",
     "measure_context_window"),
    ("output speed measurement", "lia.measure",
     "measure_generation"),
    ("LLM-equivalence estimation", "lia.measure",
     "llm_equivalence"),
)



def count_algorithms() -> int:
    """Count distinct registry algorithms resolving in live code.

    Run 14 checker: the registry listed the same callable up to
    three times (TemplateStore.search x3), inflating A. Distinct
    (module, attribute) pairs only.
    """
    import importlib
    count = 0
    seen = set()
    for _name, module_name, attr in ALGORITHM_REGISTRY:
        if (module_name, attr) in seen:
            continue
        seen.add((module_name, attr))
        try:
            obj = importlib.import_module(module_name)
            for part in attr.split("."):
                obj = getattr(obj, part)
        except (ImportError, AttributeError):
            continue
        if callable(obj):
            count += 1
    return count

def load_eval_summary() -> dict:
    """Bundled evaluation summary written by evals/run_evals.py --write."""
    path = Path(__file__).parent / "data" / "eval_summary.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def profile_for_engine(engine, eval_summary: Optional[dict] = None,
                       algorithm_count: Optional[int] = None) -> NCIProfile:
    """Build NCI inputs from a live engine plus measured eval accuracy.

    Without an evaluation summary, accuracy inputs are 0 — capability that
    was not measured is not claimed.
    """
    summary = eval_summary if eval_summary is not None else load_eval_summary()
    categories = summary.get("categories", {})
    def accuracy(names: list[str]) -> float:
        passed = sum(categories[n]["passed"] for n in names if n in categories)
        total = sum(categories[n]["total"] for n in names if n in categories)
        return passed / total if total else 0.0

    facts = engine.kb.facts
    concepts = {f.subject for f in facts} | {f.object for f in facts}
    stats = engine.templates.stats()
    inputs = NCIInputs(
        fact_count=len(facts),
        template_count=len(engine.templates),
        template_domains=len(stats["domains"]),
        avg_fact_confidence=(sum(f.confidence for f in facts) / len(facts)
                             if facts else 0.0),
        relationship_count=len(facts),
        predicate_variety=len({f.predicate for f in facts}),
        concept_count=len(concepts),
        algorithm_count=(count_algorithms()
                         if algorithm_count is None else algorithm_count),
        inference_accuracy=accuracy(
            ["inference", "novel_combination", "analogy", "causal"]),
        max_chain_depth=_max_is_a_depth(engine.kb),
        language_accuracy=accuracy(
            ["paraphrase", "typo", "understanding", "slovak", "czech",
             "german", "spanish", "french", "italian", "polish",
             "portuguese", "dutch", "russian", "ukrainian", "hungarian",
             "romanian", "bulgarian", "croatian", "serbian",
             "smalltalk", "conversation"]),
    )
    return compute_nci(inputs)


def measurement_report(engine, conversation_id=None) -> dict:
    """NCI profile + measured context/speed inputs for README.

    Kept separate from compute_nci on purpose (NCI addendum):
    context size and output speed are resource measurements,
    not NCI dimensions.
    """
    from .measure import llm_equivalence, measure_context_window
    context = measure_context_window(
        engine, conversation_id=conversation_id)
    profile = profile_for_engine(engine)
    return {"nci": {"knowledge": profile.knowledge,
                    "relationships": profile.relationships,
                    "algorithms": profile.algorithms,
                    "inference": profile.inference,
                    "language": profile.language,
                    "composite": profile.composite},
            "context": context.as_dict(),
            "llm_equivalence": llm_equivalence(context)}
