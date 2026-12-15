"""Parse an untrusted birdOS chooser plan. A plan can restrict, never authorize."""
import hashlib
import json

import components

SCHEMA = "bird-selection-v1"
PROFILES = ("packs", "native", "full", "multilib")
MAX_BYTES = 8192


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate selection field")
    return result


def validate(plan):
    if (not isinstance(plan, dict)
            or plan.keys() != {"schema", "profile", "options", "languages"}
            or plan["schema"] != SCHEMA or plan["profile"] not in PROFILES):
        raise ValueError("expected a bird-selection-v1 source plan")
    catalog = json.loads(components.CATALOG.read_bytes())
    source = catalog.get("source", {})
    if (catalog.get("schema") != 1 or source.get("schema") != SCHEMA
            or plan["profile"] not in source["profiles"]):
        raise ValueError("expected the matching birdOS source catalog")
    options, languages = plan["options"], plan["languages"]
    if (not isinstance(options, list) or not all(isinstance(o, str) for o in options)
            or options != sorted(set(options)) or not set(options) <= set(source["options"])):
        raise ValueError("choose distinct, sorted, supported source options")
    if plan["profile"] == "packs":
        if languages != "all":
            raise ValueError("split providers do not include selectable interface catalogs")
        selected, packs = components.resolve(options, catalog=catalog)
        if (selected != options or any(p != "mpv" and not p.startswith("core-") for p in packs)):
            raise ValueError("unsupported provider or missing source dependency")
    else:
        if options:
            raise ValueError("a fixed profile cannot also select split providers")
        if languages != "all":
            tags = languages.split(",") if isinstance(languages, str) else []
            if ("en" not in tags or tags != sorted(set(tags))
                    or not set(tags) <= source["languages"].keys()):
                raise ValueError("choose all or sorted supported interface languages including en")
    return plan


def split_options(plan):
    if plan["profile"] != "packs":
        raise ValueError("a fixed profile requires a SYSTEM build, not individual packs")
    return plan["options"]


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular selection file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("oversize selection file")
    try:
        return validate(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except RecursionError as exc:
        raise ValueError("nested selection") from exc


def digest(plan):
    """A stable routing suffix, not a trust anchor. Only use validated plans."""
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def match(plan, target):
    """Further constrain a signed transition, without trusting a name or a plan hash."""
    import offline

    validate(plan)
    managed = target["runtime"]
    # Fixed source profiles (including the language variants) are not
    # identified by the existing ROCKNIX full SYSTEM digest. Do not guess.
    if (plan["profile"] != "packs" or managed[offline.SYSTEM][1] != offline.SPLIT_SHA
            or "components.json" not in managed):
        raise ValueError("no verified selection binding for this SYSTEM profile")
    options, packs = components.resolve(plan["options"])
    if (target["options"] != options
            or set(managed) != {offline.SYSTEM, "components.json", *(f"packs/{p}.birdpack" for p in packs)}):
        raise ValueError("signed update differs from requested provider selection")
