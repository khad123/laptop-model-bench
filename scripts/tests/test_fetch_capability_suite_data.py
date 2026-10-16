"""Tests for the gated capability-suite fetch: the gate, the transport, the freeze and the tree.

Design references: §9.1 (one script, one gate, five-field provenance per file), §6.1-§6.3 (the
three pinned sources), §20 (the frozen model set is a seventh ``suite_digest`` component) and
§14 criterion 18. Ledger rulings R43 (an ambiguous selector refuses), R49 (one message per cause)
and R50 (provenance merges, never truncates) bind the refusals and the merge.

No test here touches the network. Every fetch runs through an injected opener, and the gate tests
assert that no opener is called at all without ``--download`` plus a ``y``.
"""

import collections
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).parents[1]))
import fetch_capability_suite_data as fetch
from capability_suite import data as suite_data
from capability_suite import manifest
from capability_suite import runner
from capability_suite import scoring
from standard100.data import canonical_json


def _jsonl(records):
    return "".join(json.dumps(record) + "\n" for record in records).encode("utf-8")


def _sha256(body):
    return hashlib.sha256(body).hexdigest()


def _disk_usage(total, used, free):
    """Mimic ``shutil.disk_usage``'s named result without touching a real filesystem."""
    return collections.namedtuple("usage", "total used free")(total, used, free)


class StubOpener:
    """An in-memory HTTP stand-in: a URL maps to a body, or to a queue of errors to raise."""

    def __init__(self, routes):
        self.routes = dict(routes)
        self.calls = []
        self.errors = {}

    def __call__(self, url):
        self.calls.append(url)
        queue = self.errors.get(url)
        if queue:
            error = queue.pop(0)
            if error is not None:
                close = getattr(error, "close", None)
                if callable(close):
                    close()
                raise error
        try:
            return self.routes[url]
        except KeyError:
            raise AssertionError(f"unexpected URL: {url}") from None


# --------------------------------------------------------------------------------------
# Fixtures: the smallest inputs that exercise every rule, shaped like the pinned sources.
# --------------------------------------------------------------------------------------

IFEVAL_RECORDS = [
    {"key": 1, "prompt": "no commas please",
     "instruction_id_list": ["punctuation:no_comma"], "kwargs": [{}]},
    {"key": 2, "prompt": "highlight two sections",
     "instruction_id_list": ["detectable_format:number_highlighted_sections"],
     "kwargs": [{"num_highlights": 2}]},
    {"key": 3, "prompt": "write five hundred words",
     "instruction_id_list": ["length_constraints:number_words"],
     "kwargs": [{"relation": "at least", "num_words": 500}]},
    {"key": 4, "prompt": "write one hundred sentences",
     "instruction_id_list": ["length_constraints:number_sentences"],
     "kwargs": [{"relation": "at least", "num_sentences": 100}]},
    {"key": 5, "prompt": "answer in english",
     "instruction_id_list": ["language:response_language"], "kwargs": [{"language": "en"}]},
    {"key": 6, "prompt": "answer in english without commas",
     "instruction_id_list": ["language:response_language", "punctuation:no_comma"],
     "kwargs": [{"language": "en"}, {}]},
    {"key": 7, "prompt": "long and many sentences",
     "instruction_id_list": ["length_constraints:number_words",
                             "length_constraints:number_sentences"],
     "kwargs": [{"num_words": 400}, {"num_sentences": 50}]},
    {"key": 8, "prompt": "no commas and two highlights",
     "instruction_id_list": ["punctuation:no_comma",
                             "detectable_format:number_highlighted_sections"],
     "kwargs": [{}, {"num_highlights": 3}]},
]

#: key 5 is language-only, keys 3 and 7 exceed the word bound, keys 4 and 7 the sentence bound,
#: the union excludes keys 3-5 and 7, and key 6 keeps a language check beside a scoreable one.
IFEVAL_EXPECTED_EXCLUSIONS = {
    "ifeval:language_only": 1,
    "ifeval:number_words_over_cap": 2,
    "ifeval:number_sentences_over_cap": 2,
    "ifeval:excluded_union": 4,
    "ifeval:language_mixed_kept": 1,
}

MMLU_ROWS = [
    {"question_id": 1, "question": "q1", "category": "math",
     "options": [f"o{i}" for i in range(10)], "answer_index": 0, "cot_content": "", "src": "x"},
    {"question_id": 2, "question": "q2", "category": "math",
     "options": [f"o{i}" for i in range(10)], "answer_index": 1, "cot_content": "", "src": "x"},
    {"question_id": 3, "question": "q3", "category": "math",
     "options": [f"o{i}" for i in range(10)], "answer_index": 2, "cot_content": "", "src": "x"},
    {"question_id": 4, "question": "q4", "category": "physics",
     "options": [f"o{i}" for i in range(10)], "answer_index": 3, "cot_content": "", "src": "x"},
    {"question_id": 5, "question": "q5", "category": "physics",
     "options": [f"o{i}" for i in range(10)], "answer_index": 4, "cot_content": "", "src": "x"},
    {"question_id": 6, "question": "q6", "category": "physics",
     "options": [f"o{i}" for i in range(9)], "answer_index": 5, "cot_content": "", "src": "x"},
]

BFCL_SMALL_CATEGORIES = (
    "simple", "multiple", "parallel", "parallel_multiple", "java", "javascript",
)


def _bfcl_record(category, index):
    return {
        "id": f"{category}_{index}",
        "question": [[{"role": "user", "content": f"call {category} {index}"}]],
        "function": [{
            "name": f"f_{category}_{index}",
            "description": "",
            # BFCL's own Python-ish type dialect, not JSON Schema: the freeze must translate it.
            "parameters": {
                "type": "dict",
                "properties": {
                    "where": {"type": "String"},
                    "count": {"type": "int"},
                    "amount": {"type": "float"},
                    "tags": {"type": "Array", "items": {"type": "String"}},
                    "extra": {"type": "anything_at_all"},
                },
                "required": ["where"],
                "additionalProperties": {"type": "Boolean"},
            },
        }],
    }


def _type_values(node):
    """Return every ``"type"`` string anywhere inside a JSON-shaped node."""
    values = []
    if isinstance(node, dict):
        if isinstance(node.get("type"), str):
            values.append(node["type"])
        for child in node.values():
            values.extend(_type_values(child))
    elif isinstance(node, list):
        for child in node:
            values.extend(_type_values(child))
    return values


def _bfcl_answer(category, index):
    return {"id": f"{category}_{index}", "ground_truth": [{"f": {"a": [1]}}]}


SOURCE_FIXTURE = {
    "ifeval_input_data.jsonl": ("https://example.invalid/ifeval", "rev-ifeval"),
    "mmlu_pro_test_rows": ("https://example.invalid/mmlu", "rev-mmlu"),
}
for _category in (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE):
    SOURCE_FIXTURE[f"BFCL_v3_{_category}.json"] = (
        f"https://example.invalid/BFCL_v3_{_category}.json", "rev-bfcl")
for _category in BFCL_SMALL_CATEGORIES:
    SOURCE_FIXTURE[f"possible_answer/BFCL_v3_{_category}.json"] = (
        f"https://example.invalid/possible_answer/BFCL_v3_{_category}.json", "rev-bfcl")


def _sources(keys=SOURCE_FIXTURE):
    return {
        key: {"url": url, "revision": revision, "sha256": hashlib.sha256(
            key.encode("utf-8")).hexdigest(), "size_bytes": 100 + index, "licence": "apache-2.0"}
        for index, (key, (url, revision)) in enumerate(sorted(keys.items()))
    }


def _small_raw():
    return {
        "sources": _sources(),
        "ifeval": [dict(record) for record in IFEVAL_RECORDS],
        "mmlu_pro": [dict(row) for row in MMLU_ROWS],
        "bfcl": {
            category: [_bfcl_record(category, index) for index in range(1)]
            for category in (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE)
        },
        "bfcl_possible_answer": {
            category: [_bfcl_answer(category, index) for index in range(1)]
            for category in BFCL_SMALL_CATEGORIES
        },
        "retrieved_at": "2026-10-16T00:00:00Z",
    }


def _pool_raw(per_category):
    """A raw source whose BFCL candidate pool is ``per_category`` rows per stratum.

    ``SMALL_COUNTS`` draws one item per AST category plus one irrelevance item, so with
    ``per_category > 1`` the candidate pool is strictly larger than the draw -- the shape a real
    fetch has (1,390 pinned rows, 144 drawn) and the shape the one-row fixture cannot show.
    """
    raw = _small_raw()
    raw["bfcl"] = {
        category: [_bfcl_record(category, index) for index in range(per_category)]
        for category in (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE)
    }
    raw["bfcl_possible_answer"] = {
        category: [_bfcl_answer(category, index) for index in range(per_category)]
        for category in BFCL_SMALL_CATEGORIES
    }
    return raw


SMALL_COUNTS = {"ifeval": 3, "mmlu_pro": 6, "bfcl": 6, "bfcl_irrelevance": 1}


def _freeze(raw=None, counts=None, models=("model-b.gguf", "model-a.gguf")):
    return fetch.freeze(
        raw if raw is not None else _small_raw(),
        SMALL_COUNTS if counts is None else counts,
        models=list(models),
        scorer_version=scoring.SCORER_VERSION,
        checker_version=scoring.CHECKER_VERSION,
    )


def _payloads(items):
    return {item["id"]: item["payload"] for item in items}


# --------------------------------------------------------------------------------------
# The gate
# --------------------------------------------------------------------------------------


class GateTests(unittest.TestCase):
    def test_without_download_no_request_is_made_and_the_exit_code_is_zero(self):
        with mock.patch.object(fetch, "_open",
                               side_effect=AssertionError("a request was made")), \
                mock.patch.object(fetch, "discover_model_names",
                                  side_effect=AssertionError("the hub was read")), \
                mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(fetch.main([]), 0)

    def test_without_download_the_plan_is_printed_with_every_url_and_revision(self):
        stdout = io.StringIO()
        with mock.patch.object(fetch, "_open", side_effect=AssertionError("a request was made")), \
                mock.patch("sys.stdout", stdout):
            fetch.main([])
        text = stdout.getvalue()
        self.assertIn(fetch.IFEval_URL, text)
        self.assertIn(fetch.MMLU_PRO_ROWS_URL, text)
        self.assertIn(f"{fetch.BFCL_URL}BFCL_v3_simple.json", text)
        self.assertIn(f"{fetch.BFCL_URL}possible_answer/BFCL_v3_simple.json", text)
        for revision in (fetch.IFEVAL_REVISION, fetch.MMLU_PRO_REVISION, fetch.BFCL_REVISION):
            self.assertIn(revision, text)

    def test_with_download_and_a_declined_prompt_makes_no_request(self):
        stdout = io.StringIO()
        with mock.patch.object(fetch, "_open", side_effect=AssertionError("a request was made")), \
                mock.patch.object(fetch, "discover_model_names",
                                  side_effect=AssertionError("the hub was read")), \
                mock.patch("builtins.input", return_value="n"), \
                mock.patch("sys.stdout", stdout):
            self.assertEqual(fetch.main(["--download"]), 0)
        self.assertIn("Cancelled; no request was made.", stdout.getvalue())

    def test_download_without_a_model_set_refuses_before_any_request(self):
        with mock.patch.object(fetch, "_open", side_effect=AssertionError("a request was made")), \
                mock.patch.object(fetch, "discover_model_names", return_value=[]), \
                mock.patch("builtins.input", return_value="y"), \
                mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(fetch.main(["--download"]), 1)

    def test_a_disk_refusal_happens_before_any_request(self):
        with mock.patch.object(fetch, "_open", side_effect=AssertionError("a request was made")), \
                mock.patch.object(fetch, "discover_model_names", return_value=["m.gguf"]), \
                mock.patch.object(fetch, "check_disk", return_value="not enough room"), \
                mock.patch("builtins.input", return_value="y"), \
                mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(fetch.main(["--download"]), 1)

    def test_a_dry_run_writes_nothing_under_the_tasks_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            with mock.patch.object(fetch, "TASKS_DIR", tasks_dir), \
                    mock.patch.object(fetch, "_open",
                                      side_effect=AssertionError("a request was made")), \
                    mock.patch("sys.stdout", io.StringIO()):
                fetch.main([])
            self.assertFalse(tasks_dir.exists())


# --------------------------------------------------------------------------------------
# The transport
# --------------------------------------------------------------------------------------


class TransportTests(unittest.TestCase):
    def test_a_429_is_retried_and_the_retry_succeeds(self):
        url = "https://example.invalid/x"
        opener = StubOpener({url: b"{}"})
        opener.errors[url] = [HTTPError(url, 429, "Too Many Requests", {}, None)]
        with mock.patch("time.sleep") as sleep:
            self.assertEqual(fetch.fetch_json(url, opener=opener), {})
        self.assertEqual(len(opener.calls), 2)
        sleep.assert_called_once()

    def test_a_persistent_429_refuses_rather_than_returning_a_partial_body(self):
        url = "https://example.invalid/x"
        opener = StubOpener({url: b"{}"})
        opener.errors[url] = [HTTPError(url, 429, "Too Many Requests", {}, None)] * fetch.RETRY_ATTEMPTS
        with mock.patch("time.sleep"):
            with self.assertRaises(RuntimeError) as context:
                fetch.fetch_json(url, opener=opener)
        self.assertEqual(len(opener.calls), fetch.RETRY_ATTEMPTS)
        self.assertIn("429", str(context.exception))
        self.assertIn(url, str(context.exception))

    def test_a_client_error_is_not_retried(self):
        url = "https://example.invalid/missing"
        opener = StubOpener({})
        opener.errors[url] = [HTTPError(url, 404, "Not Found", {}, None)]
        with mock.patch("time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                fetch.fetch_json(url, opener=opener)
        self.assertEqual(len(opener.calls), 1)
        sleep.assert_not_called()

    def test_the_default_opener_is_resolved_at_call_time_not_at_import(self):
        with mock.patch.object(fetch, "_open",
                               side_effect=AssertionError("a request was made")):
            with self.assertRaises(AssertionError):
                fetch.fetch_json("https://example.invalid/x")

    def test_every_request_carries_the_descriptive_user_agent(self):
        response = mock.MagicMock()
        response.read.return_value = b"{}"
        response.__enter__.return_value = response
        with mock.patch.object(fetch, "urlopen", return_value=response) as opened:
            fetch._open("https://example.invalid/x")
        request = opened.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), fetch.USER_AGENT)

    def test_a_truncated_response_body_refuses(self):
        opener = StubOpener({"https://example.invalid/x": b'{"rows": [1, '})
        with self.assertRaises(ValueError):
            fetch.fetch_json("https://example.invalid/x", opener=opener)

    def test_the_rows_transport_requests_one_hundred_rows_per_page(self):
        self.assertEqual(fetch.MMLU_PRO_PAGE, 100)

    def test_the_rows_transport_carries_the_pinned_revision_in_every_url(self):
        opener = _mmlu_opener(total=3, revision="pinned-revision")
        fetch.fetch_rows("pinned-revision", opener=opener, expected_rows=3)
        self.assertTrue(opener.calls)
        for url in opener.calls:
            self.assertIn("revision=pinned-revision", url)

    def test_the_rows_transport_pages_until_num_rows_total(self):
        opener = _mmlu_opener(total=fetch.MMLU_PRO_ROW_COUNT, revision=fetch.MMLU_PRO_REVISION)
        with mock.patch("time.sleep"):
            rows = fetch.fetch_rows(fetch.MMLU_PRO_REVISION, opener=opener)
        self.assertEqual(len(rows), fetch.MMLU_PRO_ROW_COUNT)

    def test_the_rows_transport_refuses_a_served_total_that_is_not_the_pinned_one(self):
        opener = _mmlu_opener(total=3, revision=fetch.MMLU_PRO_REVISION)
        with self.assertRaises(ValueError) as context:
            fetch.fetch_rows(fetch.MMLU_PRO_REVISION, opener=opener)
        self.assertIn("serves 3 rows", str(context.exception))
        self.assertIn(f"pinned {fetch.MMLU_PRO_ROW_COUNT}", str(context.exception))

    def test_the_rows_transport_verifies_the_field_set(self):
        opener = _mmlu_opener(total=3, row_field="answer_index", drop=True)
        with self.assertRaises(ValueError) as context:
            fetch.fetch_rows("rev", opener=opener, expected_rows=3)
        self.assertIn("answer_index", str(context.exception))

    def test_the_rows_transport_verifies_num_rows_total(self):
        opener = _mmlu_opener(total=3, announced=4)
        with self.assertRaises(ValueError) as context:
            fetch.fetch_rows("rev", opener=opener, expected_rows=3)
        self.assertIn("4", str(context.exception))
        self.assertIn("3", str(context.exception))

    def test_a_short_page_refuses(self):
        opener = _mmlu_opener(total=3, short_page=True)
        with self.assertRaises(ValueError):
            fetch.fetch_rows("rev", opener=opener, expected_rows=3)

    def test_ifeval_refuses_a_prompt_count_that_is_not_the_pinned_one(self):
        opener = StubOpener({fetch.IFEval_URL: _jsonl(IFEVAL_RECORDS)})
        with self.assertRaises(ValueError) as context:
            fetch.fetch_ifeval(opener=opener)
        self.assertIn(str(fetch.IFEVAL_PROMPT_COUNT), str(context.exception))

    def test_ifeval_refuses_a_record_missing_its_kwargs(self):
        records = [dict(record) for record in IFEVAL_RECORDS]
        records[0].pop("kwargs")
        opener = StubOpener({fetch.IFEval_URL: _jsonl(records)})
        with mock.patch.object(fetch, "IFEVAL_PROMPT_COUNT", len(records)):
            with self.assertRaises(ValueError) as context:
                fetch.fetch_ifeval(opener=opener)
        self.assertIn("kwargs", str(context.exception))

    def test_bfcl_refuses_a_line_count_that_is_not_pinned(self):
        routes = {}
        for category in (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE):
            routes[f"{fetch.BFCL_URL}BFCL_v3_{category}.json"] = _jsonl(
                [_bfcl_record(category, index) for index in range(1)])
        opener = StubOpener(routes)
        with self.assertRaises(ValueError) as context:
            fetch.fetch_bfcl(opener=opener)
        self.assertIn("BFCL_v3_simple.json", str(context.exception))

    def test_bfcl_names_the_file_and_line_of_an_unparseable_line(self):
        routes = {}
        for category in (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE):
            routes[f"{fetch.BFCL_URL}BFCL_v3_{category}.json"] = _jsonl(
                [_bfcl_record(category, index) for index in range(1)])
        routes[f"{fetch.BFCL_URL}BFCL_v3_multiple.json"] = b"{\n"
        opener = StubOpener(routes)
        with mock.patch.object(fetch, "BFCL_CATEGORY_COUNTS",
                               {category: 1 for category in
                                (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE)}):
            with self.assertRaises(ValueError) as context:
                fetch.fetch_bfcl(opener=opener)
        self.assertIn("BFCL_v3_multiple.json", str(context.exception))
        self.assertIn("line 1", str(context.exception))


class RetryPatienceTests(unittest.TestCase):
    """R76: patient paging, capped backoff and transient-transport retries that never sleep for real."""

    def test_the_patience_defaults_are_pinned(self):
        self.assertEqual(fetch.RETRY_ATTEMPTS, 8)
        self.assertEqual(fetch.RETRY_MAX_SECONDS, 60.0)
        self.assertEqual(fetch.MMLU_PAGE_DELAY_SECONDS, 1.0)

    def test_a_rows_page_that_503s_twice_then_succeeds_returns_all_rows(self):
        total = 3
        opener = _mmlu_opener(total=total, revision="rev")
        rows_url = fetch.MMLU_PRO_ROWS_URL.replace(fetch.MMLU_PRO_REVISION, "rev")
        first_page = f"{rows_url}&offset=0&length={fetch.MMLU_PRO_PAGE}"
        opener.errors[first_page] = [HTTPError(first_page, 503, "Service Unavailable", {}, None)] * 2
        with mock.patch("time.sleep"):
            rows = fetch.fetch_rows("rev", opener=opener, expected_rows=total)
        self.assertEqual(len(rows), total)
        self.assertEqual(opener.calls.count(first_page), 3)

    def test_a_persistent_5xx_refuses_naming_the_status_and_the_attempt_count(self):
        url = "https://example.invalid/x"
        opener = StubOpener({url: b"{}"})
        opener.errors[url] = [
            HTTPError(url, 503, "Service Unavailable", {}, None)
        ] * fetch.RETRY_ATTEMPTS
        with mock.patch("time.sleep"):
            with self.assertRaises(RuntimeError) as context:
                fetch.fetch_json(url, opener=opener)
        message = str(context.exception)
        self.assertEqual(len(opener.calls), fetch.RETRY_ATTEMPTS)
        self.assertIn("503", message)
        self.assertIn(url, message)
        self.assertIn(str(fetch.RETRY_ATTEMPTS), message)
        self.assertIn("attempt", message)

    def test_the_backoff_is_capped_at_retry_max_seconds(self):
        url = "https://example.invalid/x"
        opener = StubOpener({url: b"{}"})
        opener.errors[url] = [
            HTTPError(url, 429, "Too Many Requests", {}, None)
        ] * fetch.RETRY_ATTEMPTS
        with mock.patch("time.sleep") as sleep:
            with self.assertRaises(RuntimeError):
                fetch.fetch_json(url, opener=opener)
        delays = [call.args[0] for call in sleep.call_args_list]
        self.assertEqual(len(delays), fetch.RETRY_ATTEMPTS - 1)
        self.assertTrue(all(delay <= fetch.RETRY_MAX_SECONDS for delay in delays))
        self.assertEqual(delays[-1], fetch.RETRY_MAX_SECONDS)

    def test_a_transport_error_is_retried_and_the_retry_succeeds(self):
        url = "https://example.invalid/x"
        opener = StubOpener({url: b'{"ok": true}'})
        opener.errors[url] = [URLError("connection reset by peer")]
        with mock.patch("time.sleep") as sleep:
            self.assertEqual(fetch.fetch_json(url, opener=opener), {"ok": True})
        self.assertEqual(len(opener.calls), 2)
        sleep.assert_called_once()

    def test_a_persistent_transport_error_refuses_naming_the_error(self):
        url = "https://example.invalid/x"
        opener = StubOpener({url: b"{}"})
        opener.errors[url] = [URLError("connection reset by peer")] * fetch.RETRY_ATTEMPTS
        with mock.patch("time.sleep"):
            with self.assertRaises(RuntimeError) as context:
                fetch.fetch_json(url, opener=opener)
        message = str(context.exception)
        self.assertEqual(len(opener.calls), fetch.RETRY_ATTEMPTS)
        self.assertIn("connection reset by peer", message)
        self.assertIn(url, message)
        self.assertIn(str(fetch.RETRY_ATTEMPTS), message)

    def test_a_socket_timeout_is_retried_and_refuses_naming_the_timeout(self):
        url = "https://example.invalid/x"
        opener = StubOpener({url: b"{}"})
        # ``socket.timeout`` is ``TimeoutError`` on Python 3.10+.
        opener.errors[url] = [TimeoutError("timed out")] * fetch.RETRY_ATTEMPTS
        with mock.patch("time.sleep"):
            with self.assertRaises(RuntimeError) as context:
                fetch.fetch_json(url, opener=opener)
        message = str(context.exception)
        self.assertEqual(len(opener.calls), fetch.RETRY_ATTEMPTS)
        self.assertIn("timed out", message)
        self.assertIn(url, message)

    def test_the_inter_page_delay_is_applied_once_between_each_pair_of_pages(self):
        total = 250  # 3 pages -> 2 inter-page delays
        opener = _mmlu_opener(total=total, revision="rev")
        with mock.patch("time.sleep") as sleep:
            rows = fetch.fetch_rows("rev", opener=opener, expected_rows=total)
        self.assertEqual(len(rows), total)
        pages = -(-total // fetch.MMLU_PRO_PAGE)
        self.assertEqual(sleep.call_count, pages - 1)
        sleep.assert_has_calls([mock.call(fetch.MMLU_PAGE_DELAY_SECONDS)] * (pages - 1))

    def test_the_page_delay_is_injectable_so_a_test_never_waits(self):
        total = 250
        opener = _mmlu_opener(total=total, revision="rev")
        with mock.patch("time.sleep") as sleep:
            fetch.fetch_rows("rev", opener=opener, expected_rows=total, page_delay=0.0)
        self.assertEqual(sleep.call_count, 2)
        sleep.assert_has_calls([mock.call(0.0), mock.call(0.0)])

    def test_a_single_page_transport_applies_no_page_delay(self):
        opener = _mmlu_opener(total=3, revision="rev")
        with mock.patch("time.sleep") as sleep:
            fetch.fetch_rows("rev", opener=opener, expected_rows=3)
        self.assertEqual(len(opener.calls), 2)  # one info request and one rows page
        sleep.assert_not_called()

    def test_ifeval_and_bfcl_transports_apply_no_page_delay(self):
        records = [dict(record) for record in IFEVAL_RECORDS]
        routes = {fetch.IFEval_URL: _jsonl(records)}
        for category in (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE):
            routes[f"{fetch.BFCL_URL}BFCL_v3_{category}.json"] = _jsonl(
                [_bfcl_record(category, 0)])
        for category in BFCL_SMALL_CATEGORIES:
            routes[f"{fetch.BFCL_URL}possible_answer/BFCL_v3_{category}.json"] = _jsonl(
                [_bfcl_answer(category, 0)])
        with mock.patch.object(fetch, "IFEVAL_PROMPT_COUNT", len(records)), \
                mock.patch.object(fetch, "BFCL_CATEGORY_COUNTS",
                                  {category: 1 for category in
                                   (*BFCL_SMALL_CATEGORIES, manifest.BFCL_IRRELEVANCE)}), \
                mock.patch.object(fetch, "BFCL_POSSIBLE_ANSWER_COUNTS",
                                  {category: 1 for category in BFCL_SMALL_CATEGORIES}), \
                mock.patch("time.sleep") as sleep:
            fetch.fetch_ifeval(opener=StubOpener(routes))
            fetch.fetch_bfcl(opener=StubOpener(routes))
        sleep.assert_not_called()


def _mmlu_opener(total, announced=None, row_field="answer_index", drop=False, short_page=False,
                 revision="rev"):
    """Build a stub serving the MMLU-Pro info and rows endpoints for ``total`` synthetic rows."""
    announced = total if announced is None else announced
    rows = []
    for index in range(total):
        row = {"question_id": index, "question": f"q{index}", "category": "math",
               "options": [f"o{i}" for i in range(10)], "answer_index": 0}
        if drop:
            row.pop(row_field)
        rows.append({"row_idx": index, "row": row})
    info_url = fetch.MMLU_PRO_INFO_URL.replace(fetch.MMLU_PRO_REVISION, revision)
    rows_url = fetch.MMLU_PRO_ROWS_URL.replace(fetch.MMLU_PRO_REVISION, revision)
    routes = {
        info_url: json.dumps({"dataset_info": {"default": {
            "features": {name: {} for name in
                         ("question_id", "question", "options", "answer_index", "category")},
            "splits": {"test": {"num_examples": total}}}}}).encode("utf-8"),
    }
    offset = 0
    while offset < total:
        page_rows = rows[offset:offset + fetch.MMLU_PRO_PAGE]
        if short_page:
            page_rows = page_rows[:-1]
        body = json.dumps({
            "features": [{"name": name} for name in
                         ("question_id", "question", "options", "answer_index", "category")],
            "rows": page_rows,
            "num_rows_total": announced,
            "num_rows_per_page": fetch.MMLU_PRO_PAGE,
        }).encode("utf-8")
        routes[f"{rows_url}&offset={offset}&length={fetch.MMLU_PRO_PAGE}"] = body
        offset += fetch.MMLU_PRO_PAGE
    return StubOpener(routes)


# --------------------------------------------------------------------------------------
# Provenance
# --------------------------------------------------------------------------------------


class ProvenanceTests(unittest.TestCase):
    def test_provenance_refuses_a_file_that_was_never_fetched(self):
        with self.assertRaises(ValueError) as context:
            fetch._source_entries({}, [])
        self.assertIn(fetch.IFEval_URL, str(context.exception))

    def test_every_source_entry_carries_the_five_provenance_fields(self):
        for entry in fetch._source_entries(_full_routes(), _full_mmlu()).values():
            self.assertEqual(
                sorted(entry),
                ["licence", "revision", "sha256", "size_bytes", "url"])


# --------------------------------------------------------------------------------------
# The disk floor
# --------------------------------------------------------------------------------------

class DiskTests(unittest.TestCase):
    def test_the_floor_refuses_a_fetch_that_would_leave_less_than_two_gib(self):
        gib = 1024 ** 3
        usage = _disk_usage(10 * gib, int(7.5 * gib), int(2.5 * gib))
        with mock.patch.object(shutil, "disk_usage", return_value=usage):
            refusal = fetch.check_disk(Path("."), 1 * gib)
        self.assertIsNotNone(refusal)
        self.assertIn("2.0 GiB", refusal)

    def test_enough_disk_is_not_a_refusal(self):
        usage = _disk_usage(10 * 1024 ** 3, 1, 9 * 1024 ** 3)
        with mock.patch.object(shutil, "disk_usage", return_value=usage):
            self.assertIsNone(fetch.check_disk(Path("."), 10_000_000))

    def test_a_directory_that_does_not_exist_yet_is_measured_through_its_parent(self):
        with tempfile.TemporaryDirectory() as temporary:
            missing = Path(temporary) / "capability-suite-v1" / "deep"
            self.assertIsNone(fetch.check_disk(missing, 10_000_000))
            self.assertFalse(missing.exists())


# --------------------------------------------------------------------------------------
# Model discovery (§20: every non-mmproj GGUF, no exclusion list)
# --------------------------------------------------------------------------------------


class ModelDiscoveryTests(unittest.TestCase):
    def test_discovery_keeps_chat_ggufs_and_drops_only_mmproj_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            snapshot = Path(temporary) / "models--org--repo" / "snapshots" / "abc"
            snapshot.mkdir(parents=True)
            for name in ("chat.gguf", "mmproj-chat.gguf", "Qwen3.5-4B-Q4_K_M.gguf"):
                (snapshot / name).write_bytes(b"x")
            self.assertEqual(fetch.discover_model_names(Path(temporary)),
                             ["Qwen3.5-4B-Q4_K_M.gguf", "chat.gguf"])

    def test_discovery_drops_a_trailing_mmproj_asset_too(self):
        with tempfile.TemporaryDirectory() as temporary:
            snapshot = Path(temporary) / "models--org--repo" / "snapshots" / "abc"
            snapshot.mkdir(parents=True)
            for name in ("Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf", "chat.gguf"):
                (snapshot / name).write_bytes(b"x")
            self.assertEqual(fetch.discover_model_names(Path(temporary)), ["chat.gguf"])

    def test_the_hub_universe_is_the_eighteen_chat_ggufs_with_the_five_projectors_dropped(self):
        with tempfile.TemporaryDirectory() as temporary:
            snapshot = Path(temporary) / "models--org--repo" / "snapshots" / "abc"
            snapshot.mkdir(parents=True)
            projectors = (
                "mmproj-google_gemma-3-4b-it-bf16.gguf",
                "mmproj-Qwen_Qwen3.5-0.8B-bf16.gguf",
                "mmproj-Qwen_Qwen3.5-2B-bf16.gguf",
                "mmproj-Qwen_Qwen3.5-4B-bf16.gguf",
                "Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf",
            )
            chats = [f"chat-{index:02d}.gguf" for index in range(18)]
            for name in (*projectors, *chats):
                (snapshot / name).write_bytes(b"x")
            names = fetch.discover_model_names(Path(temporary))
            self.assertEqual(len(names), 18)
            self.assertEqual(names, sorted(chats))
            self.assertFalse(any("mmproj" in name.lower() for name in names))

    def test_an_absent_hub_discovers_nothing_rather_than_guessing(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(fetch.discover_model_names(Path(temporary) / "absent"), [])


class DiscoveryConsolidationTests(unittest.TestCase):
    """R69: one discovery rule, not two. ``runner.discover_models`` owns it."""

    def _hub(self, temporary):
        snapshot = Path(temporary) / "models--org--repo" / "snapshots" / "abc"
        snapshot.mkdir(parents=True)
        for name in ("chat.gguf", "mmproj-chat.gguf",
                     "Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf",
                     "Qwen_Qwen3.5-4B-Q4_K_M.gguf"):
            (snapshot / name).write_bytes(b"x")
        return Path(temporary)

    def test_the_fetch_and_the_runner_agree_on_the_model_set(self):
        with tempfile.TemporaryDirectory() as temporary:
            hub = self._hub(temporary)
            names = fetch.discover_model_names(hub)
            models = runner.discover_models(hub)
            self.assertEqual(names, sorted(path.name for path in models))
            self.assertEqual(names, ["Qwen_Qwen3.5-4B-Q4_K_M.gguf", "chat.gguf"])

    def test_a_trailing_mmproj_asset_is_excluded_from_both(self):
        with tempfile.TemporaryDirectory() as temporary:
            hub = self._hub(temporary)
            names = fetch.discover_model_names(hub)
            models = runner.discover_models(hub)
            self.assertFalse(any("mmproj" in name.lower() for name in names))
            self.assertFalse(any("mmproj" in path.name.lower() for path in models))
            self.assertNotIn("Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf", names)

    def test_the_adapter_adds_no_exclusion_the_runner_does_not_apply(self):
        with tempfile.TemporaryDirectory() as temporary:
            hub = self._hub(temporary)
            self.assertIn("Qwen_Qwen3.5-4B-Q4_K_M.gguf", fetch.discover_model_names(hub))


# --------------------------------------------------------------------------------------
# The BFCL schema translation: BFCL's type dialect -> JSON Schema, at freeze time
# --------------------------------------------------------------------------------------


def _materialize(value, items):
    """Write ``items`` in the frozen shape and materialise the tasks from ``value``."""
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "items.jsonl"
        with path.open("w", encoding="utf-8") as stream:
            for item in items:
                stream.write(json.dumps(item) + "\n")
        return suite_data.materialize_tasks(value, path)


class BFCLSchemaTranslationTests(unittest.TestCase):
    def test_every_dialect_name_maps_to_its_json_schema_type(self):
        for name, schema_type in (
            ("dict", "object"),
            ("float", "number"),
            ("long", "integer"),
            ("int", "integer"),
            ("String", "string"),
            ("str", "string"),
            ("Boolean", "boolean"),
            ("bool", "boolean"),
            ("Array", "array"),
            ("ArrayList", "array"),
            ("tuple", "array"),
            ("list", "array"),
        ):
            self.assertEqual(fetch.translate_bfcl_type(name), schema_type, name)

    def test_a_json_schema_name_passes_through_unchanged(self):
        for name in ("object", "number", "integer", "string", "boolean", "array", "null"):
            self.assertEqual(fetch.translate_bfcl_type(name), name)

    def test_an_unrecognised_name_has_no_json_schema_type(self):
        self.assertIsNone(fetch.translate_bfcl_type("anything_at_all"))

    def test_the_mapping_constant_covers_the_measured_dialect(self):
        for name in ("dict", "float", "long", "String", "Array", "ArrayList", "Boolean",
                     "tuple", "int", "str", "bool", "list"):
            self.assertIn(name, fetch.BFCL_TYPE_MAP)

    def test_a_nested_properties_and_items_chain_is_translated(self):
        mapped = {}
        dropped = {}
        schema = {
            "type": "dict",
            "properties": {
                "when": {"type": "dict", "properties": {"iso": {"type": "String"}}},
                "tags": {"type": "Array", "items": {"type": "float"}},
                "lookup": {"type": "dict", "additionalProperties": {"type": "Boolean"}},
            },
        }
        translated = fetch.translate_parameters(schema, mapped, dropped)
        self.assertEqual(translated["type"], "object")
        self.assertEqual(translated["properties"]["when"]["type"], "object")
        self.assertEqual(translated["properties"]["when"]["properties"]["iso"]["type"], "string")
        self.assertEqual(translated["properties"]["tags"]["type"], "array")
        self.assertEqual(translated["properties"]["tags"]["items"]["type"], "number")
        self.assertEqual(
            translated["properties"]["lookup"]["additionalProperties"]["type"], "boolean")
        self.assertEqual(mapped, {"dict": 3, "String": 1, "Array": 1, "float": 1, "Boolean": 1})
        self.assertEqual(dropped, {})

    def test_an_unrecognised_type_is_dropped_and_counted_by_name(self):
        mapped = {}
        dropped = {}
        translated = fetch.translate_parameters(
            {"type": "dict", "properties": {"x": {"type": "mystery"}}}, mapped, dropped)
        self.assertNotIn("type", translated["properties"]["x"])
        self.assertEqual(translated["type"], "object")
        self.assertEqual(dropped, {"mystery": 1})
        self.assertEqual(mapped, {"dict": 1})

    def test_an_already_json_schema_schema_is_neither_mapped_nor_dropped(self):
        mapped = {}
        dropped = {}
        schema = {"type": "object", "properties": {"x": {"type": "string"}}}
        translated = fetch.translate_parameters(schema, mapped, dropped)
        self.assertEqual(translated, schema)
        self.assertEqual(mapped, {})
        self.assertEqual(dropped, {})

    def test_translation_does_not_mutate_the_input_schema(self):
        schema = {"type": "dict", "properties": {"x": {"type": "String"}}}
        fetch.translate_parameters(schema, {}, {})
        self.assertEqual(schema, {"type": "dict", "properties": {"x": {"type": "String"}}})


# --------------------------------------------------------------------------------------
# The freeze
# --------------------------------------------------------------------------------------


class FreezeTests(unittest.TestCase):
    def test_an_ifeval_prompt_whose_only_instruction_is_a_language_check_is_excluded(self):
        value, items = _freeze()
        self.assertEqual(value["selection"]["exclusions"]["ifeval:language_only"], 1)
        self.assertNotIn("ifeval:5", _payloads(items))

    def test_an_ifeval_prompt_requiring_more_than_three_hundred_words_is_excluded(self):
        value, items = _freeze()
        self.assertEqual(
            value["selection"]["exclusions"]["ifeval:number_words_over_cap"],
            IFEVAL_EXPECTED_EXCLUSIONS["ifeval:number_words_over_cap"])
        self.assertNotIn("ifeval:3", _payloads(items))

    def test_an_ifeval_prompt_requiring_more_than_forty_sentences_is_excluded(self):
        value, items = _freeze()
        self.assertEqual(
            value["selection"]["exclusions"]["ifeval:number_sentences_over_cap"],
            IFEVAL_EXPECTED_EXCLUSIONS["ifeval:number_sentences_over_cap"])
        self.assertNotIn("ifeval:4", _payloads(items))

    def test_an_ifeval_prompt_that_keeps_a_language_check_alongside_others_is_kept_and_counted(self):
        value, items = _freeze()
        self.assertEqual(value["selection"]["exclusions"]["ifeval:language_mixed_kept"], 1)
        self.assertIn("ifeval:6", _payloads(items))

    def test_the_language_mixed_kept_caveat_is_recorded(self):
        value, _ = _freeze()
        caveats = value["selection"]["caveats"]
        self.assertIn("ifeval:language_mixed_kept", caveats)
        caveat = caveats["ifeval:language_mixed_kept"]
        self.assertIn("upper bound", caveat)
        self.assertEqual(value["selection"]["exclusions"]["ifeval:language_mixed_kept"], 1)

    def test_the_ifeval_exclusion_union_is_recorded_once_per_prompt(self):
        value, _ = _freeze()
        self.assertEqual(value["selection"]["exclusions"]["ifeval:excluded_union"], 4)

    def test_a_prompt_is_never_selected_twice_across_overlapping_instruction_strata(self):
        _, items = _freeze()
        ids = [item["id"] for item in items if item["id"].startswith("ifeval:")]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids.count("ifeval:6"), 1)

    def test_the_recorded_per_stratum_counts_are_the_counts_actually_drawn(self):
        value, _ = _freeze()
        allocation = manifest.per_stratum_counts(value)
        for suite in manifest.SUITES:
            self.assertEqual(sum(allocation[suite].values()), value["task_counts"][suite])

    def test_a_mmlu_pro_row_with_fewer_than_ten_options_is_ineligible(self):
        _, items = _freeze()
        self.assertNotIn("mmlu_pro:6", _payloads(items))

    def test_a_mmlu_pro_row_with_exactly_ten_options_is_eligible(self):
        _, items = _freeze()
        self.assertIn("mmlu_pro:1", _payloads(items))
        self.assertEqual(len(_payloads(items)["mmlu_pro:1"]["options"]), 10)

    def test_the_mmlu_pro_exclusion_count_is_recorded(self):
        value, _ = _freeze()
        self.assertEqual(value["selection"]["exclusions"]["mmlu_pro:not_ten_options"], 1)

    def test_the_offline_allowance_is_recorded(self):
        exclusions = _freeze()[0]["selection"]["exclusions"]
        self.assertIn("mmlu_pro:not_ten_options", exclusions)
        self.assertIn("ifeval:number_words_over_cap", exclusions)
        self.assertIn("ifeval:number_sentences_over_cap", exclusions)

    def test_the_bfcl_selection_is_one_ground_truth_per_ast_item_and_none_for_irrelevance(self):
        _, items = _freeze()
        payloads = _payloads(items)
        self.assertIsInstance(payloads["bfcl:simple_0"]["ground_truth"], list)
        self.assertTrue(payloads["bfcl:simple_0"]["ground_truth"])
        irrelevance = [key for key in payloads if key.startswith("bfcl:irrelevance")]
        self.assertTrue(irrelevance)
        for key in irrelevance:
            self.assertIsNone(payloads[key]["ground_truth"])

    def test_bfcl_possible_answers_that_do_not_align_refuse(self):
        raw = _small_raw()
        raw["bfcl_possible_answer"]["simple"] = []
        with self.assertRaises(ValueError) as context:
            _freeze(raw)
        self.assertIn("simple", str(context.exception))

    def test_every_frozen_item_carries_a_payload_hash_that_its_payload_matches(self):
        value, items = _freeze()
        payloads = _payloads(items)
        self.assertTrue(value["items"])
        for record in value["items"]:
            self.assertEqual(
                hashlib.sha256(canonical_json(payloads[record["id"]])).hexdigest(),
                record["payload_sha256"], record["id"])

    def test_every_frozen_item_records_a_source_revision_and_hash(self):
        value, _ = _freeze()
        sources = value["sources"]
        self.assertTrue(value["items"])
        for record in value["items"]:
            self.assertTrue(record["source"]["revision"])
            self.assertEqual(record["source_sha256"],
                             sources[record["source"]["file"]]["sha256"], record["id"])
            self.assertEqual(len(record["payload_sha256"]), 64)

    def test_the_manifest_carries_no_retrieval_timestamp(self):
        value, items = _freeze()
        self.assertNotIn("retrieved_at", canonical_json(value).decode("utf-8"))
        self.assertNotIn("retrieved_at", canonical_json(items).decode("utf-8"))

    def test_the_frozen_item_set_is_reproducible_from_the_same_raw_input(self):
        first_manifest, first_items = _freeze()
        second_manifest, second_items = _freeze()
        self.assertEqual(canonical_json(first_manifest), canonical_json(second_manifest))
        self.assertEqual(canonical_json(first_items), canonical_json(second_items))
        self.assertEqual(manifest.suite_digest(first_manifest),
                         manifest.suite_digest(second_manifest))

    def test_the_manifest_records_the_sorted_model_set(self):
        value, _ = _freeze(models=["model-b.gguf", "model-a.gguf"])
        self.assertEqual(value["models"], ["model-a.gguf", "model-b.gguf"])

    def test_the_model_set_is_part_of_the_suite_digest(self):
        first, _ = _freeze(models=["a.gguf"])
        second, _ = _freeze(models=["a.gguf", "b.gguf"])
        self.assertNotEqual(manifest.suite_digest(first), manifest.suite_digest(second))

    def test_task_counts_records_the_per_suite_drawn_counts(self):
        value, items = _freeze()
        self.assertEqual(sorted(value["task_counts"]), sorted(manifest.SUITES))
        for suite in manifest.SUITES:
            self.assertEqual(value["task_counts"][suite],
                             len([item for item in items if item["id"].startswith(f"{suite}:")]))

    def test_the_manifest_self_verifies(self):
        value, _ = _freeze()
        self.assertEqual(value["manifest_sha256"], manifest.manifest_digest(value))
        manifest.validate_manifest(value)

    def test_the_counts_are_the_defaults_when_none_are_passed(self):
        value, _ = fetch.freeze(_small_raw(), None, models=["a.gguf"],
                                scorer_version="s", checker_version="c")
        self.assertEqual(value["suite_counts"], manifest.DEFAULT_COUNTS)

    def test_two_suites_never_share_an_item_id(self):
        _, items = _freeze()
        ids = [item["id"] for item in items]
        self.assertEqual(len(ids), len(set(ids)))

    def test_the_bfcl_template_version_names_the_json_schema_translation(self):
        self.assertEqual(suite_data.PROMPT_TEMPLATE_VERSIONS["bfcl"],
                         fetch.BFCL_SCHEMA_TRANSLATION_VERSION)

    def test_the_bfcl_prompt_template_version_is_a_suite_digest_component(self):
        first, _ = _freeze()
        with mock.patch.dict(suite_data.PROMPT_TEMPLATE_VERSIONS,
                             {"bfcl": "bfcl-tools-json-schema-v2"}):
            second, _ = _freeze()
        self.assertNotEqual(manifest.suite_digest(first), manifest.suite_digest(second))

    def test_the_selection_records_the_schema_translation_counts(self):
        value, _ = _freeze()
        record = value["selection"]["bfcl_schema_translation"]
        self.assertEqual(record["version"], fetch.BFCL_SCHEMA_TRANSLATION_VERSION)
        self.assertEqual(record["mapped"]["dict"], 7)
        self.assertEqual(record["mapped"]["String"], 14)
        self.assertEqual(record["dropped"]["anything_at_all"], 7)
        # absent-not-zero: a dialect name that never occurred is absent, never 0
        self.assertNotIn("tuple", record["mapped"])
        self.assertNotIn("long", record["mapped"])
        self.assertTrue(all(count > 0 for count in record["mapped"].values()))
        self.assertTrue(all(count > 0 for count in record["dropped"].values()))

    def test_the_recorded_counts_are_the_frozen_payloads_not_the_candidate_pool(self):
        # the real fetch returns 1,390 pinned BFCL rows and draws 144, so a candidate-scope record
        # would read ~10x the payload. This fixture's pool is 3x its draw, so the same bug is
        # visible here: the recorded counts must be the frozen payloads' counts.
        raw = _pool_raw(per_category=3)
        value, items = _freeze(raw, SMALL_COUNTS)
        frozen = [item for item in items if item["id"].startswith("bfcl:")]
        self.assertEqual(len(frozen), 7)  # one AST item per category plus one irrelevance item
        self.assertEqual(sum(len(rows) for rows in raw["bfcl"].values()), 21)  # the pool is 3x
        record = value["selection"]["bfcl_schema_translation"]
        # every frozen item's parameters root was a "dict", so the payload says "object" 7 times and
        # the record must agree with the payload rather than with the 21-row pool
        frozen_dicts = sum(
            1 for item in frozen
            if item["payload"]["function"][0]["parameters"]["type"] == "object")
        self.assertEqual(frozen_dicts, len(frozen))
        self.assertEqual(record["mapped"]["dict"], frozen_dicts)
        self.assertEqual(record["mapped"]["dict"], 7)
        self.assertEqual(record["mapped"]["String"], 14)
        self.assertEqual(record["dropped"]["anything_at_all"], 7)

    def test_the_payload_hash_is_the_translated_payloads_hash(self):
        # payload_sha256 is computed from the same dict the items file writes, so it must move when
        # the translator's output for an item moves: a digest/payload divergence cannot slip back in
        baseline, _ = _freeze()
        baseline_hashes = {record["id"]: record["payload_sha256"]
                           for record in baseline["items"]}
        real = fetch.translate_bfcl_functions

        def tampered(functions, mapped, dropped):
            translated = real(functions, mapped, dropped)
            for function in translated:
                if function.get("name") == "f_simple_0":
                    function["description"] = "tampered"
            return translated

        with mock.patch.object(fetch, "translate_bfcl_functions", tampered):
            changed, _ = _freeze()
        changed_hashes = {record["id"]: record["payload_sha256"]
                          for record in changed["items"]}
        self.assertNotEqual(baseline_hashes["bfcl:simple_0"], changed_hashes["bfcl:simple_0"])
        for item_id, digest in baseline_hashes.items():
            if item_id != "bfcl:simple_0":
                self.assertEqual(digest, changed_hashes[item_id], item_id)


    def test_no_frozen_bfcl_item_carries_a_non_json_schema_type(self):
        _, items = _freeze()
        checked = 0
        for item in items:
            if not item["id"].startswith("bfcl:"):
                continue
            checked += 1
            values = _type_values(item["payload"]["function"])
            self.assertTrue(values)
            self.assertTrue(set(values) <= fetch.JSON_SCHEMA_TYPES, (item["id"], values))
        self.assertTrue(checked)

    def test_the_openai_tools_wrapper_survives_the_translation(self):
        value, items = _freeze()
        tasks = _materialize(value, items)
        bfcl = [task for task in tasks if task["suite"] == "bfcl"]
        self.assertTrue(bfcl)
        for task in bfcl:
            tool = task["tools"][0]
            self.assertEqual(tool["type"], "function")
            self.assertTrue(tool["function"]["name"])
            self.assertTrue(set(_type_values(tool["function"]["parameters"]))
                            <= fetch.JSON_SCHEMA_TYPES)


# --------------------------------------------------------------------------------------
# The frozen tree: the same contract, over a freeze this test performs
# --------------------------------------------------------------------------------------


def _full_ifeval(count=fetch.IFEVAL_PROMPT_COUNT):
    return [{"key": index, "prompt": f"prompt {index}",
             "instruction_id_list": ["punctuation:no_comma"], "kwargs": [{}]}
            for index in range(count)]


MMLU_CATEGORIES = ("biology", "business", "chemistry", "computer science", "economics",
                   "engineering", "health", "history", "law", "math", "other", "philosophy",
                   "physics", "psychology")


def _full_mmlu(count=fetch.MMLU_PRO_ROW_COUNT):
    """Serve the pinned row count, so the end-to-end gate exercises the real-count path."""
    rows = []
    for index in range(count):
        rows.append({"question_id": index, "question": f"q{index}",
                     "category": MMLU_CATEGORIES[index % len(MMLU_CATEGORIES)],
                     "options": [f"o{i}" for i in range(10)],
                     "answer_index": index % 10})
    return rows


def _full_routes():
    """Every URL the fetch needs, served from full-sized synthetic sources."""
    routes = {fetch.IFEval_URL: _jsonl(_full_ifeval())}
    rows = _full_mmlu()
    routes[fetch.MMLU_PRO_INFO_URL] = json.dumps({"dataset_info": {"default": {
        "features": {name: {} for name in
                     ("question_id", "question", "options", "answer_index", "category")},
        "splits": {"test": {"num_examples": len(rows)}}}}}).encode("utf-8")
    offset = 0
    while offset < len(rows):
        page = rows[offset:offset + fetch.MMLU_PRO_PAGE]
        routes[f"{fetch.MMLU_PRO_ROWS_URL}&offset={offset}&length={fetch.MMLU_PRO_PAGE}"] = \
            json.dumps({"features": [{"name": name} for name in
                                     ("question_id", "question", "options", "answer_index",
                                      "category")],
                        "rows": [{"row_idx": index, "row": row}
                                 for index, row in enumerate(page, offset)],
                        "num_rows_total": len(rows),
                        "num_rows_per_page": fetch.MMLU_PRO_PAGE}).encode("utf-8")
        offset += fetch.MMLU_PRO_PAGE
    for category, count in fetch.BFCL_CATEGORY_COUNTS.items():
        routes[f"{fetch.BFCL_URL}BFCL_v3_{category}.json"] = _jsonl(
            [_bfcl_record(category, index) for index in range(count)])
    for category, count in fetch.BFCL_POSSIBLE_ANSWER_COUNTS.items():
        routes[f"{fetch.BFCL_URL}possible_answer/BFCL_v3_{category}.json"] = _jsonl(
            [_bfcl_answer(category, index) for index in range(count)])
    return routes


class FrozenTreeTests(unittest.TestCase):
    """Drive the whole gate over synthetic sources, then load the tree it wrote."""

    def _fetch_into(self, tasks_dir):
        opener = StubOpener(_full_routes())
        models = ["model-b.gguf", "model-a.gguf"]
        with mock.patch.object(fetch, "_open", opener), \
                mock.patch.object(fetch, "discover_model_names", return_value=models), \
                mock.patch.object(fetch, "check_disk", return_value=None), \
                mock.patch.object(fetch, "TASKS_DIR", tasks_dir), \
                mock.patch.object(fetch, "MMLU_PAGE_DELAY_SECONDS", 0.0), \
                mock.patch("time.sleep"), \
                mock.patch("builtins.input", return_value="y"), \
                mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(fetch.main(["--download"]), 0)
        return opener

    def test_a_confirmed_download_writes_the_three_artifacts_and_requests_every_url(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            opener = self._fetch_into(tasks_dir)
            expected = 1 + 1 + len(_full_mmlu()) // fetch.MMLU_PRO_PAGE + 1 \
                + len(fetch.BFCL_CATEGORY_COUNTS) + len(fetch.BFCL_POSSIBLE_ANSWER_COUNTS)
            self.assertEqual(len(opener.calls), expected)
            for name in ("manifest.json", "items.jsonl", "sources.json"):
                self.assertTrue((tasks_dir / name).is_file(), name)

    def test_the_written_manifest_self_verifies_and_materialises_every_item(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            self._fetch_into(tasks_dir)
            value = manifest.load_manifest(tasks_dir / "manifest.json")
            self.assertEqual(value["manifest_sha256"], manifest.manifest_digest(value))
            tasks = suite_data.materialize_tasks(value, tasks_dir / "items.jsonl")
            self.assertEqual(len(tasks), 60 + 150 + 120 + 24)
            self.assertEqual(value["task_counts"],
                             {"ifeval": 60, "mmlu_pro": 150, "bfcl": 144})

    def test_no_frozen_bfcl_item_carries_a_non_json_schema_type_value(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            self._fetch_into(tasks_dir)
            value = manifest.load_manifest(tasks_dir / "manifest.json")
            tasks = suite_data.materialize_tasks(value, tasks_dir / "items.jsonl")
            bfcl = [task for task in tasks if task["suite"] == "bfcl"]
            self.assertTrue(bfcl)
            for task in bfcl:
                values = _type_values(task["payload"]["function"])
                self.assertTrue(values, task["id"])
                self.assertTrue(set(values) <= fetch.JSON_SCHEMA_TYPES, (task["id"], values))

    def test_the_written_manifest_records_the_model_set_and_the_source_revisions(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            self._fetch_into(tasks_dir)
            value = manifest.load_manifest(tasks_dir / "manifest.json")
            self.assertEqual(value["models"], ["model-a.gguf", "model-b.gguf"])
            self.assertEqual(value["sources"]["ifeval_input_data.jsonl"]["revision"],
                             fetch.IFEVAL_REVISION)
            self.assertEqual(value["sources"]["mmlu_pro_test_rows"]["revision"],
                             fetch.MMLU_PRO_REVISION)
            self.assertEqual(value["sources"]["BFCL_v3_simple.json"]["revision"],
                             fetch.BFCL_REVISION)

    def test_the_written_manifest_records_the_scoring_modules_versions(self):
        # single home (R58): the fetch defines neither value; it records capability_suite.scoring's
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            self._fetch_into(tasks_dir)
            value = manifest.load_manifest(tasks_dir / "manifest.json")
            self.assertEqual(value["scorer_version"], scoring.SCORER_VERSION)
            self.assertEqual(value["checker_version"], scoring.CHECKER_VERSION)

    def test_every_frozen_item_cites_the_source_key_its_hash_comes_from(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            self._fetch_into(tasks_dir)
            value = manifest.load_manifest(tasks_dir / "manifest.json")
            self.assertTrue(value["items"])
            for record in value["items"]:
                source_file = record["source"]["file"]
                self.assertIn(source_file, value["sources"], record["id"])
                self.assertEqual(value["sources"][source_file]["sha256"],
                                 record["source_sha256"], record["id"])

    def test_sources_json_carries_the_timestamp_the_licence_and_the_byte_size(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            self._fetch_into(tasks_dir)
            sources = json.loads((tasks_dir / "sources.json").read_text(encoding="utf-8"))
            entry = sources["ifeval_input_data.jsonl"]
            self.assertIn("retrieved_at", entry)
            self.assertEqual(entry["licence"], "apache-2.0")
            self.assertEqual(entry["size_bytes"], len(_jsonl(_full_ifeval())))
            self.assertEqual(entry["sha256"], _sha256(_jsonl(_full_ifeval())))

    def test_a_sources_write_merges_and_never_truncates_a_previous_entry(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary)
            tasks_dir.mkdir(parents=True, exist_ok=True)
            previous = {"old.json": {"url": "u", "revision": "r", "sha256": "0" * 64,
                                     "size_bytes": 1, "licence": "mit",
                                     "retrieved_at": "2026-01-01T00:00:00Z"}}
            (tasks_dir / "sources.json").write_text(json.dumps(previous), encoding="utf-8")
            fetch.write_frozen(tasks_dir, {"manifest_sha256": "x"}, [],
                               {"new.json": {"url": "u2", "revision": "r2", "sha256": "1" * 64,
                                             "size_bytes": 2, "licence": "mit",
                                             "retrieved_at": "2026-02-02T00:00:00Z"}})
            merged = json.loads((tasks_dir / "sources.json").read_text(encoding="utf-8"))
            self.assertIn("old.json", merged)
            self.assertIn("new.json", merged)

    def test_no_frozen_item_payload_carries_a_retrieval_timestamp_or_a_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            tasks_dir = Path(temporary) / "capability-suite-v1"
            self._fetch_into(tasks_dir)
            text = (tasks_dir / "items.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("retrieved_at", text)
            self.assertNotIn("/home/", text)


if __name__ == "__main__":
    unittest.main()
