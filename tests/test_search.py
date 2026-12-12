from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.core import Core
from bitroot.domain.errors import InvalidInputError
from bitroot.domain.memory import MemoryKind, Provenance, SourceType
from bitroot.domain.relationships import is_test_path
from bitroot.domain.scope import ChangeKind, rule_scope, scope_tags, task_kinds
from bitroot.domain.search import (
    ResultKind,
    code_query,
    concern_queries,
    covered_units,
    index_terms,
    memory_query,
    mentioned_paths,
    process_rank,
    query_terms,
    query_units,
    split_identifier,
)
from bitroot.interfaces.cli.app import app
from bitroot.scanner import ScanOptions
from bitroot.services.memory import AnchorSpec, NewMemory
from bitroot.services.search import match_expression

NO_GIT = ScanOptions(use_git=False)
HUMAN = Provenance(SourceType.HUMAN, "ada")
AGENT = Provenance(SourceType.AGENT, "claude-code")

SHOP = {
    "auth/session.py": '''
class SessionManager:
    """Creates and expires login sessions."""
    def create_session(self, user_id): ...
    def expire_session(self, session_id): ...

def authenticate(username, password):
    """Check credentials and start a session."""
''',
    "auth/tokens.py": '''
import jwt

def verify_token(token):
    """Validate a signed JWT access token."""

def issue_token(user_id):
    """Sign a new access token."""
''',
    "billing/payments.py": '''
class PaymentService:
    """Charges customers through the payment gateway."""
    def charge(self, amount_cents, card):
        """Charge a card, amounts in cents."""
    def refund(self, charge_id):
        """Refund a previous charge."""
''',
    "billing/invoices.py": '''
def render_invoice(order):
    """Produce a PDF invoice."""

def send_invoice(order, email):
    """Email an invoice to the customer."""
''',
    "users/repository.ts": """
export class UserRepository {
  /** Load one user. */
  getUserById(id: string) {}
  listActiveUsers() {}
}
export interface UserRecord { id: string }
""",
    "notifications/email.ts": """
import nodemailer from "nodemailer";
export function sendEmail(to: string, subject: string) {}
export function renderTemplate(name: string) {}
""",
    "catalog/products.py": """
class ProductCatalog:
    def search_products(self, text): ...
    def get_product(self, sku): ...
""",
    "orders/checkout.py": '''
def place_order(cart, customer):
    """Create an order from a cart."""

def calculate_tax(order):
    """Sales tax for an order."""
''',
    "tests/test_payments.py": '''
def test_charge_in_cents():
    """PaymentService.charge charges cents."""
''',
}


@pytest.fixture
def shop(core: Core, tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    for rel, code in SHOP.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code.lstrip())
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    return root


def titles(core: Core, root: Path, query: str, **kwargs: object) -> list[str]:
    return [h.title for h in core.search.search(root, query, **kwargs).hits]  # type: ignore[arg-type]


# -- terms -------------------------------------------------------------------------


def test_identifier_splitting() -> None:
    assert split_identifier("getUserByID") == ["get", "user", "by", "id"]
    assert split_identifier("HTTPServerError") == ["http", "server", "error"]
    assert split_identifier("max_retries2") == ["max", "retries", "2"]
    assert index_terms("PaymentService.charge", None, "a/b_c") == (
        "paymentservice payment service charge a b_c b c"
    )


def test_query_terms_and_match_expression_are_injection_safe() -> None:
    terms = query_terms('How does "auth" OR NEAR(x, y) work for getUserById?')
    assert terms == ["auth", "near", "x", "y", "work", "getuserbyid", "get", "user", "id"]
    assert match_expression(["auth", "id"]) == '"auth"* OR "id"'
    assert query_terms("how does it work") == ["work"]
    assert query_terms("the of and") == []


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_x.py", True),
        ("pkg/test_x.py", True),
        ("src/x_test.go", True),
        ("web/button.test.tsx", True),
        ("web/__tests__/a.ts", True),
        ("src/testing_utils.py", False),
        ("src/contest.py", False),
    ],
)
def test_is_test_path(path: str, expected: bool) -> None:
    assert is_test_path(path) is expected


def test_code_query_keeps_paths_and_drops_working_words() -> None:
    wrapped = (
        "You are working in this repository. Complete this task by editing the code:\n\n"
        "Let `bitroot memory export` write a CSV file in src/bitroot/cli.py.\n\n"
        "Do not ask questions. Make the changes you judge necessary, then reply with a "
        "short summary of what you changed."
    )
    query = code_query(wrapped)
    assert query.startswith("src/bitroot/cli.py ")
    for word in ("bitroot", "memory", "export", "CSV"):
        assert word in query.split()
    for word in ("repository", "task", "code", "changes", "summary", "Let"):
        assert word not in query.split()
    assert code_query("add the code") == "add the code"  # nothing left: the task as is


def test_memory_query_drops_paths_and_working_words() -> None:
    task = "You are working in this repository. Add a cancelled_at timestamp in shopcore/orders.py"
    assert memory_query(task) == "cancelled_at timestamp"
    assert mentioned_paths(task + " and api.py, see docs/x") == [
        "shopcore/orders.py",
        "api.py",
        "docs/x",
    ]


def test_query_coverage_counts_words_not_subterms() -> None:
    units = query_units("authentication flow for getUserById")
    assert units == [["authentication"], ["flow"], ["getuserbyid", "get", "user", "id"]]
    assert covered_units(units, ["authenticate", "user"]) == 2  # stem prefix; sub-term
    assert covered_units(units, ["workflow"]) == 0


def test_partial_matches_rank_below_full_matches(core: Core, shop: Path) -> None:
    hits = core.search.search(shop, "expire session", kinds=[ResultKind.SYMBOL]).hits
    full = [h for h in hits if not any("words" in a for a in h.adjustments)]
    assert hits[0] in full
    partial = next(h for h in hits if h not in full)
    assert partial.adjustments[0] == "x0.5 matched 1 of 2 words"


# -- relevance (a small golden set) -----------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected_top"),
    [
        ("authentication", "authenticate"),  # stemming
        ("user by id", "UserRepository.getUserById"),  # camelCase splitting
        ("verify jwt token", "verify_token"),
        ("refund a charge", "PaymentService.refund"),
        ("send email", "sendEmail"),
        ("expire session", "SessionManager.expire_session"),
        ("sales tax", "calculate_tax"),  # docstring match
    ],
)
def test_golden_queries(core: Core, shop: Path, query: str, expected_top: str) -> None:
    assert titles(core, shop, query, kinds=[ResultKind.SYMBOL])[0] == expected_top


def test_file_hits_include_import_matches(core: Core, shop: Path) -> None:
    hits = core.search.search(shop, "nodemailer", kinds=[ResultKind.FILE]).hits
    assert [h.path for h in hits] == ["notifications/email.ts"]
    assert hits[0].adjustments == ["x0.5 whole-file match"]


def test_tests_rank_below_implementation(core: Core, shop: Path) -> None:
    hits = core.search.search(shop, "charge cents", kinds=[ResultKind.SYMBOL]).hits
    assert hits[0].title == "PaymentService.charge"
    test_hit = next(h for h in hits if h.title == "test_charge_in_cents")
    assert "x0.8 test code" in test_hit.adjustments


def test_hits_explain_what_matched(core: Core, shop: Path) -> None:
    (hit,) = core.search.search(shop, "getUserById", limit=1).hits
    assert hit.kind is ResultKind.SYMBOL
    assert (hit.path, hit.start_line, hit.symbol_kind) == ("users/repository.ts", 3, "method")
    assert "getuserbyid" in hit.matched


def test_query_validation(core: Core, shop: Path) -> None:
    with pytest.raises(InvalidInputError, match="no searchable words"):
        core.search.search(shop, "how does it")
    with pytest.raises(InvalidInputError, match="limit"):
        core.search.search(shop, "token", limit=0)


# -- memories in search ------------------------------------------------------------


def add_memory(core: Core, root: Path, title: str, **kwargs: object) -> str:
    defaults: dict[str, object] = {"kind": MemoryKind.DECISION, "body": "", "provenance": HUMAN}
    defaults.update(kwargs)
    return core.memory.add(root, NewMemory(title=title, **defaults)).id  # type: ignore[arg-type]


def test_confidence_affects_memory_ranking(core: Core, shop: Path) -> None:
    agent = add_memory(core, shop, "Refunds are asynchronous", provenance=AGENT)
    human = add_memory(core, shop, "Refunds are asynchronous", provenance=HUMAN)
    hits = core.search.search(shop, "refunds asynchronous", kinds=[ResultKind.MEMORY]).hits
    assert [h.ref for h in hits] == [human, agent]
    assert hits[0].adjustments == []
    assert hits[1].adjustments == ["x0.85 asserted memory"]


def test_memories_needing_review_are_demoted(core: Core, shop: Path) -> None:
    payments = shop / "billing" / "payments.py"
    anchored = add_memory(
        core, shop, "Gateway retries charges",
        anchors=[AnchorSpec(payments, "PaymentService.charge")],
    )  # fmt: skip
    plain = add_memory(core, shop, "Gateway retries charges")
    payments.write_text(payments.read_text().replace("amounts in cents", "amounts in euros"))
    core.index.index_project(shop, NO_GIT)

    hits = core.search.search(shop, "gateway retries", kinds=[ResultKind.MEMORY]).hits
    assert [h.ref for h in hits] == [plain, anchored]
    assert hits[1].adjustments == ["x0.7 memory needs review"]


def test_retracted_and_superseded_memories_leave_search(core: Core, shop: Path) -> None:
    first = add_memory(core, shop, "Invoices are PDF only")
    second = core.memory.add(
        shop, NewMemory(MemoryKind.DECISION, "Invoices are PDF and HTML", "", HUMAN),
        supersedes=first,
    ).id  # fmt: skip
    assert [
        h.ref for h in core.search.search(shop, "invoices", kinds=[ResultKind.MEMORY]).hits
    ] == [second]
    core.memory.retract(shop, second, "ada", "dropped")
    assert core.search.search(shop, "invoices", kinds=[ResultKind.MEMORY]).hits == []


# -- keeping the index in sync -----------------------------------------------------


def test_index_runs_update_search_incrementally(core: Core, shop: Path) -> None:
    checkout = shop / "orders" / "checkout.py"
    checkout.write_text(checkout.read_text().replace("calculate_tax", "compute_vat"))
    (shop / "catalog" / "products.py").unlink()
    core.index.index_project(shop, NO_GIT)

    assert "calculate_tax" not in titles(core, shop, "calculate tax")
    assert titles(core, shop, "compute vat", kinds=[ResultKind.SYMBOL])[0] == "compute_vat"
    assert titles(core, shop, "product catalog") == []
    # Unchanged files are untouched and still searchable.
    assert titles(core, shop, "verify token", kinds=[ResultKind.SYMBOL])[0] == "verify_token"


def test_outdated_search_index_is_rebuilt_on_use(core: Core, shop: Path) -> None:
    core._conn.execute("DELETE FROM search_index")
    core._conn.execute("DELETE FROM search_docs")
    core._conn.execute("UPDATE projects SET search_version = NULL")
    add_memory(core, shop, "Use idempotency keys for charges")  # while index is outdated
    assert titles(core, shop, "verify token", kinds=[ResultKind.SYMBOL])[0] == "verify_token"
    assert titles(core, shop, "idempotency", kinds=[ResultKind.MEMORY]) == [
        "Use idempotency keys for charges"
    ]


def test_search_is_scoped_to_project(core: Core, shop: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    other.mkdir()
    (other / "x.py").write_text("def unrelated(): ...\n")
    core.projects.init_project(other)
    core.index.index_project(other, NO_GIT)
    assert titles(core, other, "verify token") == []
    assert titles(core, shop, "unrelated") == []


# -- context packages --------------------------------------------------------------


def test_context_pulls_in_memories_anchored_to_relevant_code(core: Core, shop: Path) -> None:
    payments = shop / "billing" / "payments.py"
    anchored = add_memory(
        core, shop, "Never retry declined cards",  # shares no words with the task
        kind=MemoryKind.CONSTRAINT,
        anchors=[AnchorSpec(payments, "PaymentService.charge")],
    )  # fmt: skip
    package = core.search.context(shop, "refund")
    assert package.code[0].title in {"PaymentService.refund", "PaymentService.charge"}
    assert [(m.memory.id, m.reason) for m in package.memories] == [
        (anchored, "anchored to billing/payments.py::PaymentService.charge")
    ]
    assert package.warnings == []
    assert package.indexed_at is not None


def memory_titles(core: Core, root: Path, task: str) -> list[str]:
    return [m.memory.title for m in core.search.context(root, task).memories]


def test_briefing_memories_ignore_generic_working_words(core: Core, shop: Path) -> None:
    add_memory(core, shop, "Never edit a committed migration; add a new one")
    assert memory_titles(core, shop, "Edit the code to add refunds of charges") == []


def test_concern_queries_name_what_a_task_implies() -> None:
    assert concern_queries("Remember when the order was cancelled") == [
        "time timestamp datetime clock now utc timezone"
    ]
    assert any(q.startswith("configuration") for q in concern_queries("Read it from SHOP_BASE"))
    assert any(q.startswith("time") for q in concern_queries("Keep refunded_at on orders"))
    assert any(q.startswith("error") for q in concern_queries("Reject empty carts"))
    assert concern_queries("Rename the variable in api.py") == []


def test_rules_reach_tasks_that_imply_their_concern(core: Core, shop: Path) -> None:
    """A task often implies a rule's concern without its words (ADR 0036)."""
    add_memory(core, shop, "Timestamps come from clock.now(), never datetime.now()")
    add_memory(core, shop, "Read configuration with settings.get(NAME), never os.environ")
    add_memory(core, shop, "Invoices are numbered per account")
    found = memory_titles(core, shop, "Remember when an order was refunded")
    assert found == ["Timestamps come from clock.now(), never datetime.now()"]
    found = memory_titles(core, shop, "Send refund receipts to the address in RECEIPT_INBOX")
    assert "Read configuration with settings.get(NAME), never os.environ" in found
    assert "Timestamps come from clock.now(), never datetime.now()" not in found


def test_one_distinctive_word_is_enough_for_a_rule(core: Core, shop: Path) -> None:
    add_memory(core, shop, "Orders are placed from carts by checkout, with tax for the order")
    add_memory(core, shop, "Timestamps come from clock.now()")
    found = memory_titles(core, shop, "Record a timestamp when an order is placed from a cart")
    assert "Timestamps come from clock.now()" in found


def test_rules_on_files_named_in_the_task_are_included(core: Core, shop: Path) -> None:
    add_memory(
        core, shop, "Keep this module free of global state",
        anchors=[AnchorSpec(shop / "billing" / "invoices.py")],
    )  # fmt: skip
    package = core.search.context(shop, "Rename things in billing/invoices.py please")
    assert [(m.memory.title, m.reason) for m in package.memories] == [
        ("Keep this module free of global state", "anchored to billing/invoices.py")
    ]


def test_rules_on_imported_modules_are_included(core: Core, tmp_path: Path) -> None:
    root = tmp_path / "app"
    (root / "app").mkdir(parents=True)
    (root / "app" / "__init__.py").write_text("")
    (root / "app" / "errors.py").write_text("class AppError(Exception): ...\n")
    (root / "app" / "orders.py").write_text(
        "from app.errors import AppError\n\n"
        "def reject_order(order):\n    raise AppError('rejected')\n"
    )
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    add_memory(
        core, root, "Raise errors from app.errors, never ValueError",
        anchors=[AnchorSpec(root / "app" / "errors.py")],
    )  # fmt: skip
    # No concern cue in this wording, so only the import can bring the rule in.
    package = core.search.context(root, "handle an order whose quantity is negative")
    assert [m.reason for m in package.memories] == [
        "anchored to app/errors.py, which app/orders.py uses"
    ]


def test_rules_matching_the_task_outrank_unrelated_rules_on_its_file(
    core: Core, tmp_path: Path
) -> None:
    """Rules on the file a task touches that share no words with it rank below a rule
    on an imported module that does (ADR 0039)."""
    root = tmp_path / "app"
    (root / "app").mkdir(parents=True)
    (root / "app" / "__init__.py").write_text("")
    (root / "app" / "cdn.py").write_text("def purge(url):\n    pass\n")
    (root / "app" / "stories.py").write_text(
        "from app.cdn import purge\n\n"
        "def fix_headline(story, text):\n    story.headline = text\n    purge(story.url)\n"
    )
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    stories = AnchorSpec(root / "app" / "stories.py")
    for title in ("Invoice numbers are sequential", "Totals are integer pence"):
        add_memory(core, root, title, anchors=[stories])
    add_memory(core, root, "Editors correct a headline typo through the corrections desk")
    add_memory(
        core, root, "Purge the CDN page after editors change a published story",
        anchors=[AnchorSpec(root / "app" / "cdn.py")],
    )  # fmt: skip
    titles = memory_titles(core, root, "Let editors correct a typo in a headline")
    purge = titles.index("Purge the CDN page after editors change a published story")
    assert purge < titles.index("Invoice numbers are sequential")
    assert purge < titles.index("Totals are integer pence")


def test_one_file_cannot_crowd_out_other_rules(core: Core, shop: Path) -> None:
    payments = shop / "billing" / "payments.py"
    for n in range(5):
        add_memory(core, shop, f"Payments rule {n}", anchors=[AnchorSpec(payments)])
    found = memory_titles(core, shop, "refund a charge")
    assert len([t for t in found if t.startswith("Payments rule")]) == 3


def test_context_limits_and_warnings(core: Core, shop: Path) -> None:
    package = core.search.context(shop, "session", max_code=2, max_files=0, max_memories=0)
    assert len(package.code) == 2 and package.files == [] and package.memories == []

    session = shop / "auth" / "session.py"
    session.write_text(session.read_text() + "\n# edited\n")
    core._conn.execute("UPDATE files SET content_hash = 'changed' WHERE path = 'auth/session.py'")
    warnings = core.search.context(shop, "session").warnings
    assert any("changed since they were parsed" in w for w in warnings)


def test_context_on_unindexed_project_warns(core: Core, tmp_path: Path) -> None:
    root = tmp_path / "fresh"
    root.mkdir()
    core.projects.init_project(root)
    package = core.search.context(root, "anything at all")
    assert package.code == [] and package.memories == []
    assert package.warnings == ["Project has never been indexed: run `bitroot index` first."]


# -- CLI ---------------------------------------------------------------------------

runner = CliRunner()


def test_cli_search_and_context(bitroot_home: Path, tmp_path: Path) -> None:
    root = tmp_path / "shop"
    for rel, code in SHOP.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(code.lstrip())
    p = ["-p", str(root)]
    runner.invoke(app, ["init", str(root)])
    runner.invoke(app, ["index", str(root)])
    anchor = f"{root}/billing/payments.py::PaymentService.charge"
    runner.invoke(
        app, ["memory", "add", "constraint", "Never retry declined cards", "-s", anchor, *p]
    )

    result = runner.invoke(app, ["search", "verify jwt token", "-n", "2", "--explain", *p])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[0] == "function  verify_token  auth/tokens.py:3"
    assert "matched" in result.output

    payload = json.loads(
        runner.invoke(app, ["search", "refund", "--json", "-k", "symbol", *p]).output
    )
    assert payload["hits"][0]["title"] == "PaymentService.refund"

    markdown = runner.invoke(app, ["context", "issue a refund", *p]).output
    assert markdown.startswith("# Context: issue a refund")
    assert "**Never retry declined cards** — constraint, verified" in markdown
    assert "`billing/payments.py`" in markdown

    as_json = json.loads(
        runner.invoke(app, ["context", "issue a refund", "--format", "json", *p]).output
    )
    assert as_json["memories"][0]["reason"].startswith("anchored to")

    empty = runner.invoke(app, ["search", "the and of", "--json", *p])
    assert json.loads(empty.output)["error"]["code"] == "invalid_input"


# -- file words: finding code by what its body says -------------------------------------


def test_file_words_extraction() -> None:
    from bitroot.domain.search import MAX_FILE_WORDS, file_words

    words = file_words("parseHTTPRequest(x) # retry the 42 times\n" + "a" * 60 + " the")
    assert words.split() == ["parsehttprequest", "parse", "http", "request", "retry", "times"]
    many = file_words(" ".join(f"w{i}x" for i in range(MAX_FILE_WORDS + 50)))
    assert len(many.split()) == MAX_FILE_WORDS


def test_files_are_found_by_words_in_their_bodies(core: Core, tmp_path: Path) -> None:
    root = tmp_path / "site"
    (root / "js").mkdir(parents=True)
    # No declarations name the concept; only the body and a comment mention it.
    (root / "js" / "main.js").write_text(
        "// Show the newsletter popup after scrolling\n"
        "window.addEventListener('scroll', () => { openNewsletterPopup(); });\n"
    )
    (root / "data.json").write_text('{"newsletter": true}\n')  # data files: not indexed
    (root / "README.md").write_text("# Site\n\nThe newsletter popup is optional.\n")
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    hits = core.search.search(root, "newsletter popup", kinds=(ResultKind.FILE,)).hits
    assert {h.path for h in hits} == {"js/main.js", "README.md"}

    # Edits replace the words; deleted files take theirs with them.
    (root / "js" / "main.js").write_text("// Dark mode toggle\nfunction toggle() {}\n")
    core.index.index_project(root, NO_GIT)
    paths = {h.path for h in core.search.search(root, "newsletter", kinds=(ResultKind.FILE,)).hits}
    assert paths == {"README.md"}
    (root / "README.md").unlink()
    core.index.index_project(root, NO_GIT)
    assert core.search.search(root, "newsletter").hits == []
    project = core.projects.find_project(root)
    assert set(core.index._structure.word_hashes(project.id)) == {"js/main.js"}


def test_existing_indexes_gain_words_on_the_next_refresh(core: Core, shop: Path) -> None:
    """Projects indexed before file words existed: the next refresh reads the words
    once (and records that run); after that refresh is quiet again."""
    project = core.projects.find_project(shop)
    core._conn.execute("DELETE FROM file_words")
    run = core.index.refresh(shop, NO_GIT)
    assert run is not None and run.changes is not None and run.changes.modified == 0
    assert core.index._structure.word_hashes(project.id)
    assert core.index.refresh(shop, NO_GIT) is None


def test_large_files_are_not_buried_by_their_size(core: Core, tmp_path: Path) -> None:
    """ADR 0025: a big central file that uses more of the task's words outranks a small
    file that uses fewer. BM25 length normalisation used to rank them the other way."""
    root = tmp_path / "app"
    (root / "src").mkdir(parents=True)
    filler = " ".join(f"unrelatedWord{i}" for i in range(1200))
    (root / "src" / "landing.ts").write_text(
        f"// {filler}\nexport const hero = 'aurora gradient background';\n"
    )
    (root / "src" / "theme.ts").write_text("export const auroraGradient = 1;\n")
    for i in range(6):  # ordinary files, so word rarity (IDF) is meaningful
        (root / "src" / f"util{i}.ts").write_text(f"export const helper{i} = {i};\n")
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    hits = core.search.search(root, "aurora gradient background", kinds=(ResultKind.FILE,)).hits
    assert [h.path for h in hits][:2] == ["src/landing.ts", "src/theme.ts"]


def test_file_word_scores_use_term_rarity(core: Core, shop: Path) -> None:
    """A file matching a rare word scores above one matching only a common word."""
    project = core.projects.find_project(shop)
    total, matches = core.search._search.file_word_matches(project.id, ["charge", "def"])
    assert total == len(core.index._structure.words_by_path(project.id))
    assert matches["charge"] < matches["def"]  # every Python file in the shop defines something
    scores = core.search._file_word_scores(project, ["charge", "def"])
    assert scores["billing/payments.py"] > max(
        v for k, v in scores.items() if k not in matches["charge"]
    )


# -- rules about changes in general (ADR 0041) ----------------------------------------


def test_process_rank_classes_rules_by_what_they_are_anchored_to() -> None:
    assert process_rank([]) == 3
    assert process_rank(["tests/conftest.py"]) == 0
    assert process_rank(["CHANGELOG.md"]) == 1
    assert process_rank(["docs/HISTORY.rst"]) == 1
    assert process_rank(["Makefile"]) == 2
    assert process_rank([".github/workflows/ci.yml"]) == 2
    assert process_rank(["CHANGELOG.md", "Makefile"]) == 1
    assert process_rank(["billing/payments.py"]) is None
    assert process_rank(["CHANGELOG.md", "billing/payments.py"]) is None
    assert process_rank(["tests/test_payments.py"]) is None
    assert process_rank(["CLAUDE.md"]) == 3  # an imported section that names no code
    assert process_rank([".cursor/rules/style.mdc", "AGENTS.md"]) == 3
    assert process_rank(["CLAUDE.md", "billing/payments.py"]) is None


def test_briefing_carries_rules_about_changes_in_general(core: Core, shop: Path) -> None:
    """A rule for every change shares no words with a task, so ranking alone misses it."""
    tests_rule = add_memory(
        core, shop, "New behaviour ships with a test that fails without it",
        kind=MemoryKind.CONVENTION,
    )  # fmt: skip
    add_memory(core, shop, "We chose Postgres in 2021")  # a decision: not a process rule
    package = core.search.context(shop, "refund a declined card")
    assert [(m.memory.id, m.reason) for m in package.memories] == [
        (tests_rule, "applies to changes in general")
    ]
    assert core.search.context(shop, "refund a declined card", max_memories=1).memories == []


def test_process_rules_follow_the_ranked_rules_in_order(core: Core, shop: Path) -> None:
    payments = shop / "billing" / "payments.py"
    ranked = add_memory(
        core, shop, "Refunds are asynchronous", kind=MemoryKind.CONSTRAINT,
        anchors=[AnchorSpec(payments, "PaymentService.refund")],
    )  # fmt: skip
    for title in ("Zz none", "Yy also none", "Xx third", "Ww fourth", "Vv fifth", "Uu", "Tt"):
        add_memory(core, shop, title, kind=MemoryKind.INSTRUCTION)
    ids = [m.memory.id for m in core.search.context(shop, "refund").memories]
    assert ids[0] == ranked
    assert len(ids) == 1 + 6  # at most six rules about every change (ADR 0047)
    titles = memory_titles(core, shop, "refund")[1:]
    assert titles == sorted(titles)  # no text match: same rank, then by title


def _rule(core: Core, root: Path, title: str, path: Path, high: bool = False) -> str:
    memory = core.memory.add(
        root,
        NewMemory(
            kind=MemoryKind.CONSTRAINT,
            title=title,
            body="",
            provenance=Provenance(SourceType.HUMAN, "ada"),
            tags=["severity:high"] if high else [],
            anchors=[AnchorSpec(path)],
        ),
    )
    return memory.id


def test_high_severity_rules_are_not_dropped_by_the_per_file_cap(core: Core, shop: Path) -> None:
    """ADR 0043: a crowded file's notes must not push out the rule that matters."""
    payments = shop / "billing" / "payments.py"
    for title in ("Refund notes one", "Refund notes two", "Refund notes three", "Refund four"):
        _rule(core, shop, title, payments)
    high = _rule(core, shop, "Never store card numbers", payments, high=True)
    ids = [m.memory.id for m in core.search.context(shop, "refund a payment").memories]
    assert ids[0] == high


def test_high_severity_rules_take_at_most_half_the_limit(core: Core, shop: Path) -> None:
    payments = shop / "billing" / "payments.py"
    highs = {_rule(core, shop, f"Refund rule {n}", payments, high=True) for n in range(6)}
    chosen = core.search.context(shop, "refund", max_memories=4).memories
    assert sum(m.memory.id in highs for m in chosen[:4]) >= 2
    assert all(m.memory.high_severity for m in chosen[:2])


def test_imported_decision_records_take_at_most_half_the_slots(core: Core, shop: Path) -> None:
    """ADR 0066: dozens of imported ADRs that match a task on everyday words must not
    take every slot from a team's own rule; held-back records fill slots left over."""
    adr = shop / "docs" / "adr"
    adr.mkdir(parents=True)
    for n in range(10):
        (adr / f"{n:04d}-refund.md").write_text(
            f"# ADR {n:04d}: Refund decision {n}\n\n- **Status:** Accepted\n\n"
            "## Context\n\nRefund refunds refund payment refund.\n"
        )
    core.index.index_project(shop, ScanOptions(use_git=False))
    core.memory_import.run(shop)
    payments = shop / "billing" / "payments.py"
    own = _rule(core, shop, "Refunds go back to the original card", payments)
    chosen = core.search.context(shop, "refund", max_memories=8).memories[:8]
    records = [m for m in chosen if m.memory.title.startswith("ADR")]
    assert own in {m.memory.id for m in chosen}
    assert len(records) >= 4  # held-back records still fill the remaining slots
    alone = core.search.context(shop, "refund", max_memories=2).memories[:2]
    assert sum(m.memory.title.startswith("ADR") for m in alone) == 1


def test_other_high_severity_rules_on_the_task_code_follow_as_titles(
    core: Core, shop: Path
) -> None:
    """ADR 0044: beyond the protected share, the rest are listed for the agent to judge."""
    from bitroot.interfaces.briefing import _line
    from bitroot.services.search import HIGH_TITLE_REASON

    payments = shop / "billing" / "payments.py"
    highs = {_rule(core, shop, f"Refund rule {n}", payments, high=True) for n in range(6)}
    elsewhere = _rule(core, shop, "Never log tokens", shop / "auth" / "tokens.py", True)
    memories = core.search.context(shop, "refund a payment", max_memories=4).memories
    listed = [m for m in memories if m.reason == HIGH_TITLE_REASON]
    assert {m.memory.id for m in memories} >= highs
    assert listed and all(m.memory.id in highs for m in listed)
    assert elsewhere not in {m.memory.id for m in listed}  # not on code the task reaches
    assert " — " not in _line(listed[0])  # title only


# -- rule scope: every change, or kinds of change (ADR 0047) ----------------------------


def test_rule_scope_reads_kinds_of_change_from_the_title() -> None:
    assert rule_scope("New behaviour ships with a test", [], about_changes=True).every
    assert rule_scope("Refunds are asynchronous", [], about_changes=False).by_code
    docker = rule_scope("Docker image changes pin the base image", [], about_changes=True)
    assert docker.kinds == {ChangeKind.CONTAINERS} and not docker.every
    db = rule_scope("Schema changes always come with a migration", [], about_changes=False)
    assert db.kinds == {ChangeKind.DATABASE}
    both = rule_scope("Strings in the iOS app are translated first", [], about_changes=True)
    assert both.kinds == {ChangeKind.MOBILE, ChangeKind.TEXT}
    assert not both.applies_to({ChangeKind.TEXT})  # a mobile-app rule, not for the website
    assert both.applies_to({ChangeKind.TEXT, ChangeKind.MOBILE, ChangeKind.API})


def test_tags_set_a_rules_scope() -> None:
    assert rule_scope("Refunds are asynchronous", ["scope:every"], about_changes=False).every
    tagged = rule_scope("Refunds are asynchronous", ["scope:api"], about_changes=False)
    assert tagged.kinds == {ChangeKind.API}
    assert scope_tags(["Database", "every"]) == ["scope:database", "scope:every"]
    with pytest.raises(ValueError, match="unknown scope"):
        scope_tags(["payments"])


def test_task_kinds_come_from_words_and_central_files() -> None:
    assert task_kinds("Make the phone number required at sign-up", []) == {ChangeKind.DATABASE}
    assert ChangeKind.TEXT in task_kinds("Offer the order page in Welsh", [])
    assert task_kinds("Use the segno library for QR codes", []) == {ChangeKind.DEPENDENCIES}
    assert task_kinds("Return the stock level too", ["shop/api.py"]) == {ChangeKind.API}
    assert task_kinds("Speed up the refund report", ["billing/payments.py"]) == set()


def test_a_rule_about_one_kind_of_change_does_not_take_a_general_slot(
    core: Core, shop: Path
) -> None:
    """ADR 0047: on the fourth recall set, rules such as "Docker image changes …" took
    the slots of rules about every change."""
    (shop / "Dockerfile").write_text("FROM python:3.12-slim\n")
    core.index.index_project(shop, NO_GIT)
    tests_rule = add_memory(
        core, shop, "New behaviour ships with a test", kind=MemoryKind.CONVENTION
    )
    docker = add_memory(
        core, shop, "Docker image changes pin the base image by digest",
        kind=MemoryKind.CONSTRAINT, anchors=[AnchorSpec(shop / "Dockerfile")],
    )  # fmt: skip
    refund = core.search.context(shop, "refund a declined card").memories
    assert [m.memory.id for m in refund] == [tests_rule]
    docker_task = core.search.context(shop, "run the app in a container on python 3.13").memories
    assert (docker, "applies to container changes") in [
        (m.memory.id, m.reason) for m in docker_task
    ]


def test_a_rule_about_database_changes_reaches_a_task_that_changes_the_schema(
    core: Core, shop: Path
) -> None:
    migrations = shop / "billing" / "migrations"
    migrations.mkdir()
    (migrations / "__init__.py").write_text('"""Schema migrations."""\n')
    core.index.index_project(shop, NO_GIT)
    rule = add_memory(
        core, shop, "Database changes need a new numbered migration",
        kind=MemoryKind.CONSTRAINT, anchors=[AnchorSpec(migrations / "__init__.py")],
    )  # fmt: skip
    task = "Make the postcode required when customers sign up"
    assert (rule, "applies to database changes") in [
        (m.memory.id, m.reason) for m in core.search.context(shop, task).memories
    ]
    unrelated = core.search.context(shop, "refund a declined card").memories
    assert rule not in [m.memory.id for m in unrelated]


def test_rules_matching_only_the_same_task_words_share_their_score() -> None:
    # QA-7: hundreds of "never call serviceN from handlers" rules each match "call",
    # "handlers" and their own serviceN; only Rule 42 also matches the task's "42".
    from datetime import UTC, datetime

    from bitroot.domain.memory import Confidence, Memory, MemoryStatus
    from bitroot.domain.search import ResultKind, SearchHit
    from bitroot.services.search import SearchService

    at = datetime(2026, 1, 1, tzinfo=UTC)

    def hit(n: int, score: float, matched: list[str]) -> SearchHit:
        memory = Memory(
            id=f"m{n}", project_id="p", kind=MemoryKind.INSTRUCTION, title=f"Rule {n}",
            body="", status=MemoryStatus.ACTIVE, confidence=Confidence.ASSERTED,
            provenance=Provenance(SourceType.SYSTEM, "import"), created_at=at,
            updated_at=at, last_verified_at=None, anchors=[],
        )  # fmt: skip
        return SearchHit(
            ResultKind.MEMORY, memory.id, score, memory.title, memory=memory, matched=matched
        )

    hits = [hit(42, 25.9, ["42", "call", "service42", "handlers"])] + [
        hit(n, 8.8, ["call", f"service{n}", "handlers"]) for n in range(100, 130)
    ]
    scores = SearchService._text_scores(None, "handler calling service42", hits, set())  # type: ignore[arg-type]
    assert scores["m42"] == 1.0
    assert all(scores[f"m{n}"] < 0.3 for n in range(100, 130))  # below MEMORY_FLOOR


def test_non_latin_words_are_searchable(core: Core, tmp_path: Path) -> None:
    # QA-6: words in any script are words; CJK text, written without spaces, is
    # matched by pairs of characters.
    from bitroot.domain.search import query_terms

    assert query_terms("getUserById") == ["getuserbyid", "get", "user", "id"]
    assert query_terms("привет мир") == ["привет", "мир"]
    assert "型ヒ" in query_terms("型ヒント")
    root = tmp_path / "intl"
    root.mkdir()
    (root / "CLAUDE.md").write_text(
        "# Правила\n\n## Логи\n- Не используйте глобальные переменные.\n\n"  # noqa: RUF001
        "## 型\n- 常に型ヒントを使う。\n\n## नियम\n- हमेशा लॉगिंग का उपयोग करें।\n"
    )
    (root / "app.py").write_text('def привет():\n    return "日本"\n')
    core.projects.init_project(root)
    core.index.index_project(root)
    core.memory_import.run(root)
    titles = lambda q: [h.title for h in core.search.search(root, q).hits]  # noqa: E731
    assert any("Логи" in t for t in titles("глобальные переменные"))
    assert any("型" in t for t in titles("型ヒント"))
    assert any("नियम" in t for t in titles("लॉगिंग"))
    assert any("привет" in t for t in titles("привет"))


def test_constants_are_searchable_but_not_briefed(core: Core, tmp_path: Path) -> None:
    """ADR 0089: constants make values such as plan names findable, but are kept out of
    briefing pointers, where they cost held-out tasks their only right file."""
    root = tmp_path / "site"
    (root / "billing").mkdir(parents=True)
    (root / "billing" / "plans.py").write_text(
        'PRICING = {"starter": 9, "team": 29, "enterprise": None}\n\n'
        "def render_pricing_page(plans):\n    return plans\n"
    )
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    found = core.search.search(root, "enterprise plan", kinds=[ResultKind.SYMBOL]).hits
    assert found[0].title == "PRICING" and found[0].symbol_kind == "constant"
    package = core.search.context(root, "change the enterprise pricing", max_related=0)
    assert package.code and all(h.symbol_kind != "constant" for h in package.code)
