"""The DevOps manifest (#250's decisions of 2026-12-10, ticket #261): `devops-manifest.toml` at the root, checked against
`devops-manifest.schema.json` with the standard library only (decision 4), plus what a schema cannot say. Each check has a
failing fixture written to a temp folder; the real manifest is only read."""
import itertools
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib  # standard library from Python 3.11, the suite's floor (ruff.toml's target)
import unittest

# Why: `python -m unittest tests.test_devops_manifest` from the root puts the root on sys.path, not tests/ (#91).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_roster import BUILDERS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "devops-manifest.toml")
SCHEMA = os.path.join(ROOT, "devops-manifest.schema.json")
DIRECTIVE = "#:schema ./devops-manifest.schema.json"  # Taplo checks the file against the schema it names here
HEADER = re.compile(r"^\[feature\.[a-z0-9-]+\]$")
# Why: #487 took the mod's builder off the roster and so off the schema's areas, and #491 deletes the mod's entries,
# still in that area until then (spec #480). The real manifest's check lets only their area through, and fails once no
# entry is left in it, so #491 deletes this allowance with them.
LEAVING_AREA = re.compile(r"^\$\.feature\.[a-z0-9-]+\.area: 'mod-dev' is not one of ")


# The JSON Schema 2020-12 keywords the checker implements. Why a schema using any other fails: a keyword the checker
# skipped would pass every manifest while the schema seemed to hold it to more (#250 decision 4).
ANNOTATIONS = {"$schema", "title", "description"}
ONE_SUBSCHEMA = {"additionalProperties", "propertyNames", "items", "if", "then", "else", "not"}
SUBSCHEMA_MAPS = {"properties", "$defs"}
KEYWORDS = ANNOTATIONS | ONE_SUBSCHEMA | SUBSCHEMA_MAPS | {
    "$ref", "allOf", "type", "enum", "const", "required", "pattern", "minLength", "minItems", "uniqueItems"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}


def unknown_keywords(schema, path="#"):
    """Each keyword in the schema, at any depth, that the checker does not implement."""
    if isinstance(schema, bool):
        return []
    found = ["%s: keyword %r is not checked" % (path, k) for k in schema if k not in KEYWORDS]
    for k, v in schema.items():
        if k in ONE_SUBSCHEMA:
            found += unknown_keywords(v, "%s/%s" % (path, k))
        elif k in SUBSCHEMA_MAPS:
            for name, sub in v.items():
                found += unknown_keywords(sub, "%s/%s/%s" % (path, k, name))
        elif k == "allOf":
            for i, sub in enumerate(v):
                found += unknown_keywords(sub, "%s/allOf/%d" % (path, i))
    return found


def resolve(root, ref):
    assert ref.startswith("#/"), ref  # only a pointer into the same schema
    node = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def validate(value, schema, root, path="$"):
    """Each way `value` breaks `schema`, as "<path>: <what>" messages."""
    if schema is True:
        return []
    if schema is False:
        return ["%s: not allowed" % path]
    errors = []
    if "$ref" in schema:
        errors += validate(value, resolve(root, schema["$ref"]), root, path)
    for sub in schema.get("allOf", ()):
        errors += validate(value, sub, root, path)
    if "if" in schema:
        branch = "then" if not validate(value, schema["if"], root, path) else "else"
        errors += validate(value, schema.get(branch, True), root, path)
    if "not" in schema and not validate(value, schema["not"], root, path):
        errors.append("%s: matches a schema it must not (%s)" % (path, json.dumps(schema["not"])))
    if "type" in schema and not isinstance(value, TYPES[schema["type"]]):
        return [*errors, "%s: not of type %s" % (path, schema["type"])]
    if "enum" in schema and value not in schema["enum"]:
        errors.append("%s: %r is not one of %r" % (path, value, schema["enum"]))
    if "const" in schema and value != schema["const"]:
        errors.append("%s: %r is not %r" % (path, value, schema["const"]))
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append("%s: %r does not match %s" % (path, value, schema["pattern"]))
        if len(value) < schema.get("minLength", 0):
            errors.append("%s: shorter than %d" % (path, schema["minLength"]))
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append("%s: fewer than %d items" % (path, schema["minItems"]))
        if schema.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) < len(value):
            errors.append("%s: items repeat" % path)
        for i, item in enumerate(value):
            errors += validate(item, schema.get("items", True), root, "%s[%d]" % (path, i))
    if isinstance(value, dict):
        errors += ["%s: missing required %r" % (path, k) for k in schema.get("required", ()) if k not in value]
        properties = schema.get("properties", {})
        for k, v in value.items():
            if "propertyNames" in schema:
                errors += validate(k, schema["propertyNames"], root, "%s key %r" % (path, k))
            sub = properties[k] if k in properties else schema.get("additionalProperties", True)
            errors += validate(v, sub, root, "%s.%s" % (path, k))
    return errors


def layout(text):
    """Each break of the header comment's layout: the directive on line 1, then comment lines, then each entry after one
    blank line, as its table header and one whole `key = value` line per key."""
    found = []
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()  # the final newline ends the last line
    if not lines or lines[0] != DIRECTIVE:
        found.append("line 1: not %r" % DIRECTIVE)
    start = 1
    while start < len(lines) and lines[start].startswith("#"):
        start += 1
    for n in range(start, len(lines)):
        line, before, number = lines[n], lines[n - 1], n + 1
        if line == "":
            if before == "":
                found.append("line %d: a blank line after a blank line" % number)
            elif n + 1 == len(lines):
                found.append("line %d: a blank line at the end" % number)
            elif not HEADER.match(lines[n + 1]) and lines[n + 1]:
                found.append("line %d: a blank line inside an entry" % number)
        elif HEADER.match(line):
            if before != "":
                found.append("line %d: no blank line before the entry" % number)
        elif before == "" or line[0].isspace() or len(loads_or_none(line) or ()) != 1:
            found.append("line %d: not one whole key = value in an entry" % number)
    return found


def loads_or_none(line):
    try:
        return tomllib.loads(line)
    except tomllib.TOMLDecodeError:
        return None


def problems(manifest, schema=SCHEMA):
    """Every way the manifest at `manifest` breaks the format, as messages; none when it keeps it."""
    with open(schema, encoding="utf-8") as f:
        schema = json.load(f)
    unknown = unknown_keywords(schema)
    if unknown:
        return unknown
    with open(manifest, "rb") as f:
        try:
            data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            return ["not TOML: %s" % e]
    with open(manifest, encoding="utf-8") as f:
        found = layout(f.read())
    found += validate(data, schema, schema)
    features = data.get("feature", {})
    if not isinstance(features, dict) or not all(isinstance(f, dict) for f in features.values()):
        return found  # the schema's messages say why
    ids = list(features)  # tomllib keeps the file's order
    found += ["ids out of sorted order: %r before %r" % pair for pair in itertools.pairwise(ids) if pair[0] > pair[1]]
    for id_, entry in features.items():
        needs = entry.get("needs", [])
        pointers = [("needs[%d]" % i, v) for i, v in enumerate(needs if isinstance(needs, list) else [])]
        for key, value in [*pointers, ("replaced_by", entry.get("replaced_by"))]:
            if isinstance(value, str) and value.startswith("feature:") and value[8:] not in features:
                found.append("$.feature.%s.%s: no entry %r" % (id_, key, value[8:]))
    return found


class DevopsManifestTest(unittest.TestCase):
    def fixture(self, text, schema=SCHEMA):
        """The problems of a manifest holding `text`, in a temp folder of its own."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "devops-manifest.toml")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return problems(path, schema)

    def assertProblem(self, text, expected, schema=SCHEMA):
        found = self.fixture(text, schema)
        self.assertTrue(any(expected in p for p in found), "no %r in %r" % (expected, found))

    def test_the_manifest_keeps_the_format(self):
        found = problems(MANIFEST)
        leaving = [p for p in found if LEAVING_AREA.match(p)]
        self.assertTrue(leaving, "no entry is left in the leaving area: delete LEAVING_AREA and this allowance (#491)")
        self.assertEqual([p for p in found if p not in leaving], [])

    def test_claude_md_names_the_manifests_path(self):
        # Why: the global rules' `## DevOps manifest` binds a session only where the project's CLAUDE.md names the path.
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            self.assertTrue("`devops-manifest.toml`" in f.read(), "CLAUDE.md names no `devops-manifest.toml`")

    def test_a_manifest_using_every_key_keeps_the_format(self):
        # The control: each failing fixture below changes this one in one way.
        self.assertEqual(self.fixture(GOOD), [])

    def test_an_entry_without_a_required_key_breaks_the_schema(self):
        self.assertProblem(GOOD.replace('decided = "#250"\n', "", 1), "$.feature.alpha: missing required 'decided'")

    def test_each_schema_rule_fails_its_fixture(self):
        # #250 decisions 1 and 2, each broken in GOOD in one way.
        for old, new, expected in (
            ('status = "shipped"', 'status = "done"', "$.feature.beta.status: 'done' is not one of"),
            ('area = "installer-dev"\ndoes = "Does delta."', 'area = "merger"\ndoes = "Does delta."',
             "$.feature.delta.area: 'merger' is not one of"),
            ("[feature.gamma]", "[feature.Gamma]", "$.feature key 'Gamma': 'Gamma' does not match"),
            ('does = "Will do gamma."', 'does = "Will do gamma."\nowner = "x"', "$.feature.gamma.owner: not allowed"),
            ('spec = "#261"\n', "", "$.feature.alpha: missing required 'spec'"),  # being built
            ('spec = "#262"\n', "", "$.feature.delta: missing required 'spec'"),  # being removed
            ('spec = "#261"', 'spec = "261"', "$.feature.alpha.spec: '261' does not match"),
            ('replaced_by = "nothing"\n', "", "$.feature.omega: missing required 'replaced_by'"),
            ('decided = "agent-wiki shared/devops-manifest-format.md"',
             'decided = "agent-wiki shared/devops-manifest-format.md"\nreplaced_by = "nothing"',
             "$.feature.beta: matches a schema it must not"),  # shipped carries no replacement
            ('needs = ["feature:beta", "python 3.11"]', "needs = []", "$.feature.alpha.needs: fewer than 1 items"),
            ('needs = ["feature:beta", "python 3.11"]', 'needs = ["feature:beta", "feature:beta"]',
             "$.feature.alpha.needs: items repeat"),
            ('name = "Gamma"', 'name = ""', "$.feature.gamma.name: shorter than 1"),
            ('name = "Gamma"', "name = 3", "$.feature.gamma.name: not of type string"),
        ):
            with self.subTest(new):
                self.assertIn(old, GOOD)
                self.assertProblem(GOOD.replace(old, new, 1), expected)
        self.assertProblem("[other]\nkey = 1\n", "$.other: not allowed")

    def test_a_schema_keyword_the_checker_does_not_implement_fails(self):
        with open(SCHEMA, encoding="utf-8") as f:
            schema = json.load(f)
        schema["$defs"]["feature"]["properties"]["name"]["maxLength"] = 80
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "devops-manifest.schema.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(schema, f)
        self.assertProblem(GOOD, "#/$defs/feature/properties/name: keyword 'maxLength' is not checked", path)

    def test_the_schema_is_json_schema_2020_12_and_its_areas_are_the_roster_builders(self):
        with open(SCHEMA, encoding="utf-8") as f:
            schema = json.load(f)
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["$defs"]["feature"]["properties"]["area"]["enum"], list(BUILDERS))

    def test_ids_out_of_sorted_order_fail(self):
        entries = GOOD[len(HEAD):].split("\n\n")
        entries[0], entries[1] = entries[1], entries[0]
        self.assertProblem(HEAD + "\n\n".join(entries), "ids out of sorted order: 'beta' before 'alpha'")

    def test_a_feature_reference_to_no_entry_fails(self):
        for old, new, expected in (
            ('"feature:beta", "python', '"feature:bta", "python', "$.feature.alpha.needs[0]: no entry 'bta'"),
            ('replaced_by = "feature:beta"', 'replaced_by = "feature:bta"', "$.feature.beta-old.replaced_by: no entry 'bta'"),
        ):
            with self.subTest(new):
                self.assertIn(old, GOOD)
                self.assertProblem(GOOD.replace(old, new, 1), expected)

    def test_each_layout_rule_fails_its_fixture(self):
        # The header comment's rules, which TOML and the schema do not see.
        for old, new, expected in (
            (HEAD, HEAD.replace("#:schema", "# schema", 1), "line 1: not '#:schema ./devops-manifest.schema.json'"),
            ('needs = ["feature:beta", "python 3.11"]', 'needs = [\n  "feature:beta",\n  "python 3.11",\n]',
             "line 10: not one whole key = value"),  # one line per key
            ('decided = "#250"\n\n', 'decided = "#250"\n', "line 12: no blank line before the entry"),
            ('decided = "#250"\n\n', 'decided = "#250"\n\n\n', "line 13: a blank line after a blank line"),
            ('area = "docs-writer"\n', 'area = "docs-writer"\n\n', "line 40: a blank line inside an entry"),
            ('area = "docs-writer"\n', 'area = "docs-writer"\n# Why: gamma.\n', "line 40: not one whole key = value"),
            ("# A fixture.\n\n", "# A fixture.\n", "line 3: no blank line before the entry"),
            ('replaced_by = "nothing"\n', 'replaced_by = "nothing"\n\n', "line 50: a blank line at the end"),
        ):
            with self.subTest(new):
                self.assertIn(old, GOOD)
                self.assertProblem(GOOD.replace(old, new, 1), expected)

    def test_a_table_defined_twice_is_no_toml(self):
        # Why: TOML refuses a table defined twice, so two branches adding one id cannot merge into a silent duplicate.
        self.assertProblem(HEAD + ENTRY_A + "\n" + ENTRY_A, "not TOML")


HEAD = "#:schema ./devops-manifest.schema.json\n# A fixture.\n\n"
ENTRY_A = ('[feature.alpha]\nname = "Alpha"\nstatus = "shipped"\narea = "skill-writer"\ndoes = "Does alpha."\n'
           'decided = "#1"\n')
# Every key and every status, with a `feature:<id>` in `needs` and in `replaced_by`.
GOOD = HEAD + """[feature.alpha]
name = "Alpha"
status = "being built"
spec = "#261"
area = "skill-writer"
does = "Does alpha."
needs = ["feature:beta", "python 3.11"]
decided = "#250"

[feature.beta]
name = "Beta"
status = "shipped"
area = "installer-dev"
does = "Does beta."
decided = "agent-wiki shared/devops-manifest-format.md"

[feature.beta-old]
name = "Old beta"
status = "removed"
area = "installer-dev"
does = "Did beta."
decided = "#1"
replaced_by = "feature:beta"

[feature.delta]
name = "Delta"
status = "being removed"
spec = "#262"
area = "installer-dev"
does = "Does delta."
decided = "#2"

[feature.gamma]
name = "Gamma"
status = "planned"
area = "docs-writer"
does = "Will do gamma."
decided = "#3"

[feature.omega]
name = "Omega"
status = "removed"
area = "skill-writer"
does = "Did omega."
decided = "#4"
replaced_by = "nothing"
"""


if __name__ == "__main__":
    unittest.main()
