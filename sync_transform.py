import json
import re
import sys

SRC = r"D:\Projects\Iron-Filter\Iron-Filter.rs2f"
DST = r"D:\Projects\rune-loot-filter\.sync_new_custom.rs2f"

EXEMPT = {
    "KEY_SHADES_BRONZE","KEY_SHADES_STEEL","KEY_SHADES_BLACK","KEY_SHADES_SILVER","KEY_SHADES_GOLD",
    "KEY_SHADES_RED","KEY_SHADES_BROWN","KEY_SHADES_CRIMSON","KEY_SHADES_BLACK2","KEY_SHADES_PURPLE",
    "COX_PLANKS","COX_GOLPAR","COX_BUCHU","COX_NOXIFER",
}

REQUESTED_HIDDEN_ITEMS = (
    "jangerberries", "vampyre dust", "oyster", "sapphire bolts", "bucket", "bucket of water",
    "stone scarab", "stone statuette", "stone seal", "pottery scarab", "pottery statuette",
    "hardleather body", "iron arrow", "teak logs", "uncut sapphire", "adamant crossbow (u)",
    "gold ring", "large hat", "potato", "onion", "empty sack", "cabbage", "tomato",
    "sweetcorn", "raw beef", "basket", "fishing rod", "lobster pot", "bone bolts",
    "iron kiteshield", "iron full helm",
)

# Custom: stretch the tier alpha ladder up so faint tiers stay readable.
# Upstream tier alpha: ff(SS/S) cc(A) 99(B) 66(E); C faintness lives in bg alpha 33/44 + white text.
# New:   ff(SS/S) e6(A 90%) cc(B 80%) b3(E 70%) 99(C 60%).
ALPHA_STRETCH = {"cc": "e6", "99": "cc", "70": "cc", "66": "b3", "33": "99"}
C_ALPHA = "99"  # force every C-tier block's ground text to 60% (upstream C text is a ff/33 mix)

# User request: rune ground text at 100% opacity, all tiers (flatten rune alphas only; ladder stays for everything else).
RUNES_OPAQUE = {"RUNES_SS_STYLE", "RUNES_S_STYLE", "RUNES_A_STYLE", "RUNES_B_STYLE", "RUNES_C_STYLE", "RUNES_D_STYLE", "RUNES_E_STYLE"}
RUNES_GROUND_COLOR = "ffffffff"

lines = open(SRC, encoding="utf-8", errors="replace").read().splitlines()

out = []
i = 0
n = len(lines)
stats = {"blocks": 0, "style_blocks": 0, "exempt": 0, "transformed": 0, "bg_zeroed": 0,
         "text_swapped": 0, "border_zeroed": 0, "no_bg_border": 0, "untouched_no_bg": 0, "icon_removed": 0,
         "meta_renamed": 0, "greeting_renamed": 0, "global_drops_hidden": 0, "bloodveld_head_shown": 0, "bow_string_name_fixed": 0,
         "text_stretched": 0, "menu_stretched": 0, "rune_opaque": 0, "seed_show_exceptions": 0, "combo_rune_show_exceptions": 0,
         "noted_stack_hide_rules": 0, "requested_hidden_items_added": 0}

field_pat = re.compile(r'^([ \t]*)(\w+)\s*=\s*"#([0-9a-fA-F]{8})"(\s*;.*)$')

def transform_block(header_idx, name, block_lines):
    """block_lines: list of (raw_line). header_idx: index of the #define line in block_lines.
    Returns new block lines."""
    exempt = name in EXEMPT
    stats["blocks"] += 1
    has_field = any(field_pat.match(l) for l in block_lines)
    if not has_field:
        return block_lines  # value defines, HIDE lists etc.
    stats["style_blocks"] += 1
    if exempt:
        stats["exempt"] += 1
        return block_lines

    # extract old values
    old_bg = None; old_text = None; old_border = None
    for l in block_lines:
        m = field_pat.match(l)
        if not m: continue
        fname, val = m.group(2), m.group(3).lower()
        if fname == "backgroundColor": old_bg = m.group(3)   # keep original case
        if fname == "textColor": old_text = val
        if fname == "borderColor": old_border = val

    transformed = False
    new_lines = []
    for l in block_lines:
        m = field_pat.match(l)
        if not m:
            new_lines.append(l); continue
        indent, fname, val, rest = m.groups()
        val_l = val.lower()
        newval = val
        if fname == "backgroundColor" and old_bg is not None:
            newval = "00" + old_bg[2:]
            stats["bg_zeroed"] += 1
            transformed = True
        if fname in ("textColor", "color"):
            if old_bg is not None and val_l == "ffffffff":
                newval = old_bg  # keep original bg case
                stats["text_swapped"] += 1
                transformed = True
            a = newval.lower()[:2]
            if a in ALPHA_STRETCH:
                newval = ALPHA_STRETCH[a] + newval[2:]
                stats["text_stretched"] += 1
                transformed = True
            if name.endswith("_C_STYLE") and newval.lower()[:2] != C_ALPHA:
                newval = C_ALPHA + newval[2:]
                stats["text_stretched"] += 1
                transformed = True
            if name in RUNES_OPAQUE and newval.lower() != RUNES_GROUND_COLOR:
                newval = RUNES_GROUND_COLOR
                stats["rune_opaque"] += 1
                transformed = True
        elif fname == "menuTextColor":
            a = val_l[:2]
            if a in ALPHA_STRETCH:
                newval = ALPHA_STRETCH[a] + val[2:]
                stats["menu_stretched"] += 1
                transformed = True
        elif fname == "borderColor":
            if old_bg is not None and val_l == "ffffffff":
                newval = "00" + old_bg[2:]
            else:
                newval = "00" + val[2:]
            stats["border_zeroed"] += 1
            transformed = True
        if newval != val:
            new_lines.append(f'{indent}{fname} = "#{newval}"{rest}')
        else:
            new_lines.append(l)
    if transformed:
        stats["transformed"] += 1
    else:
        stats["untouched_no_bg"] += 1
    if name.startswith("ALCHS_"):
        # custom change: no high-alch coin icon
        filtered = [l for l in new_lines if not re.match(r'^\s*icon\s*=\s*Sprite\(41,0\)', l)]
        stats["icon_removed"] += len(new_lines) - len(filtered)
        new_lines = filtered
    return new_lines

while i < n:
    line = lines[i]
    m = re.match(r'^#define\s+(\S+)', line)
    if m:
        name = m.group(1)
        block = [line]
        # multi-line continuation
        while line.rstrip().endswith("\\") and i + 1 < n:
            i += 1
            line = lines[i]
            block.append(line)
        out.extend(transform_block(i, name, block))
    else:
        out.append(line)
    i += 1

def preserve_filter_brand(out):
    """Apply the BearryJ filter name after every upstream regeneration."""
    meta_start = next((i for i, line in enumerate(out) if line.strip() == "meta {"), None)
    if meta_start is None:
        print("WARNING: meta block not found")
        return out
    meta_end = next((i for i in range(meta_start + 1, len(out)) if out[i].strip() == "}"), None)
    if meta_end is None:
        print("WARNING: meta block end not found")
        return out

    for j in range(meta_start + 1, meta_end):
        name_match = re.match(r'^(\s*name\s*=\s*)"[^"]*"(;\s*)$', out[j])
        if name_match:
            out[j] = f'{name_match.group(1)}"BearryJ\'s Iron Filter"{name_match.group(2)}'
            stats["meta_renamed"] = 1
        description_match = re.match(r'^(\s*description\s*=\s*)"[^"]*"(;\s*)$', out[j])
        if description_match:
            out[j] = f'{description_match.group(1)}"BearryJ\'s custom Ironman loot filter."{description_match.group(2)}'

    for j, line in enumerate(out):
        if line.strip() != "/*@ define:module:greetings":
            continue
        for k in range(j + 1, len(out)):
            if out[k].strip() == "*/":
                break
            greeting_match = re.match(r'^(\s*name:\s*).+$', out[k])
            if greeting_match:
                out[k] = f"{greeting_match.group(1)}Welcome to BearryJ's Iron Filter"
                stats["greeting_renamed"] = 1
                return out
        break
    print("WARNING: greetings module name not found")
    return out

def preserve_user_settings(out):
    """Keep user-selected global-drop behavior through regeneration."""
    for j, l in enumerate(out):
        m = re.match(r'^(\s*#define SHOW_GLOBAL_DROPS\s+)(true|false)(\s*)$', l)
        if m and m.group(2) != "false":
            out[j] = f'{m.group(1)}false{m.group(3)}'
            stats["global_drops_hidden"] = 1
            return out
    return out


def preserve_requested_hidden_items(out):
    """Keep the requested clutter list in the filter's global HIDE_USER rule."""
    indices = [i for i, line in enumerate(out) if line.startswith("#define HIDE_USER ")]
    if len(indices) != 1:
        raise ValueError(f"expected one HIDE_USER definition, found {len(indices)}")
    i = indices[0]
    match = re.match(r'^(\s*#define\s+HIDE_USER\s+)(\[.*\])(\s*)$', out[i])
    if not match:
        raise ValueError("could not parse HIDE_USER definition")
    try:
        existing = json.loads(match.group(2))
    except json.JSONDecodeError as exc:
        raise ValueError("could not parse HIDE_USER JSON list") from exc
    if not isinstance(existing, list) or not all(isinstance(item, str) for item in existing):
        raise ValueError("HIDE_USER must be a list of item names")
    existing_folded = {item.casefold() for item in existing}
    missing = [item for item in REQUESTED_HIDDEN_ITEMS if item.casefold() not in existing_folded]
    if missing:
        body = match.group(2)
        interior = body[:-1].rstrip()
        separator = ", " if existing else ""
        added = ", ".join(json.dumps(item, ensure_ascii=False) for item in missing)
        out[i] = match.group(1) + interior + separator + added + "]" + match.group(3)
    stats["requested_hidden_items_added"] = len(missing)
    return out

def preserve_bloodveld_head_show(out):
    """Show the C-tier bloodveld head while preserving the C-tier style."""
    rule = 'rule (name:"Ensouled bloodveld head") {PRAYER_HEADS_C_STYLE}'
    if any(l.strip() == rule for l in out):
        return out
    anchor = 'rule (name:PRAYER_HEADS_C_NAMES && !PRAYER_HEADS_C_SHOW_UNNOTED && stackable:false && (PERFECT_KILL_LISTS)))) {hideOverlay = true;}'
    for j, l in enumerate(out):
        if l.strip() == anchor:
            out.insert(j, rule)
            stats["bloodveld_head_shown"] = 1
            return out
    print("WARNING: PRAYER_HEADS_C hide anchor not found; bloodveld head show rule not inserted")
    return out

def preserve_item_name_corrections(out):
    """Keep the OSRS item spelling used by RuneLite in the fletching list."""
    for j, l in enumerate(out):
        if l.startswith("#define FLETCHING_D_NAMES ") and '"bowstring"' in l:
            out[j] = l.replace('"bowstring"', '"Bow string"', 1)
            stats["bow_string_name_fixed"] = 1
            return out
    print("WARNING: FLETCHING_D_NAMES item-name anchor not found; Bow string correction not applied")
    return out


def preserve_seed_visibility(out):
    """Show single Watermelon, Pineapple, and Potato cactus seed drops."""
    names_prefix = "#define SEEDS_D_NAMES "
    names_lines = [line for line in out if line.startswith(names_prefix)]
    if len(names_lines) != 1:
        raise ValueError(f"expected one SEEDS_D_NAMES definition, found {len(names_lines)}")
    try:
        seed_names = json.loads(names_lines[0].split(None, 2)[2])
    except (IndexError, json.JSONDecodeError) as exc:
        raise ValueError("could not parse SEEDS_D_NAMES") from exc
    requested = {"Watermelon seed", "Pineapple seed", "Potato cactus seed"}
    if not requested.issubset(set(seed_names)):
        raise ValueError(f"requested seed missing from SEEDS_D_NAMES: {sorted(requested - set(seed_names))}")

    # Remove these from area-specific hide lists, but preserve explicit user hide lists.
    area_hide_indices = [
        i for i, line in enumerate(out)
        if re.match(r"^#define\s+(?:HIDE_(?!USER(?:\b|_))\S*|\S+_HIDE)\b", line)
        and any(f'"{item}"' in line for item in requested)
    ]
    for i in area_hide_indices:
        updated = out[i]
        for item in sorted(requested):
            literal = f'"{item}"'
            if literal not in updated:
                continue
            updated, count = re.subn(rf'{re.escape(literal)},\s*', "", updated, count=1)
            if count != 1:
                updated, count = re.subn(rf',\s*{re.escape(literal)}', "", updated, count=1)
            if count != 1:
                raise ValueError(f"could not remove {item} from area hide list: {out[i].split()[1]}")
        out[i] = updated

    marker = "name:SEEDS_D_NAMES && quantity:<SEEDS_D_MIN_QUANT"
    rule_indices = [i for i, line in enumerate(out) if marker in line]
    if len(rule_indices) != 2:
        raise ValueError(f"expected two SEEDS_D_MIN_QUANT hide rules, found {len(rule_indices)}")
    for i in rule_indices:
        missing = [f' && !name:"{item}"' for item in sorted(requested) if f'!name:"{item}"' not in out[i]]
        if missing:
            out[i] = out[i].replace(marker, marker + ''.join(missing), 1)
    stats["seed_show_exceptions"] = len(area_hide_indices) + len(rule_indices)
    return out


def preserve_combo_rune_visibility(out):
    """Show every combination rune in the standard filter, even below the tier threshold."""
    requested = {"Mist rune", "Dust rune", "Mud rune", "Smoke rune", "Steam rune", "Lava rune"}
    names_prefix = "#define RUNES_E_NAMES "
    names_lines = [line for line in out if line.startswith(names_prefix)]
    if len(names_lines) != 1:
        raise ValueError(f"expected one RUNES_E_NAMES definition, found {len(names_lines)}")
    try:
        rune_names = json.loads(names_lines[0].split(None, 2)[2])
    except (IndexError, json.JSONDecodeError) as exc:
        raise ValueError("could not parse RUNES_E_NAMES") from exc
    if not requested.issubset(set(rune_names)):
        raise ValueError(f"requested combination rune missing from RUNES_E_NAMES: {sorted(requested - set(rune_names))}")

    hide_indices = [
        i for i, line in enumerate(out)
        if re.match(r"^#define\s+\S+_HIDE\b", line)
        and any(f'"{item}"' in line for item in requested)
    ]
    for i in hide_indices:
        updated = out[i]
        for item in sorted(requested):
            literal = f'"{item}"'
            while literal in updated:
                updated, count = re.subn(rf'{re.escape(literal)},\s*', "", updated, count=1)
                if count != 1:
                    updated, count = re.subn(rf',\s*{re.escape(literal)}', "", updated, count=1)
                if count != 1:
                    raise ValueError(f"could not remove {item} from area hide list: {out[i].split()[1]}")
        out[i] = updated

    marker = "name:RUNES_E_NAMES && quantity:<RUNES_E_MIN_QUANT"
    rule_indices = [i for i, line in enumerate(out) if marker in line]
    if len(rule_indices) != 2:
        raise ValueError(f"expected two RUNES_E_MIN_QUANT hide rules, found {len(rule_indices)}")
    for i in rule_indices:
        missing = [f' && !name:"{item}"' for item in sorted(requested) if f'!name:"{item}"' not in out[i]]
        if missing:
            out[i] = out[i].replace(marker, marker + ''.join(missing), 1)
    stats["combo_rune_show_exceptions"] = len(hide_indices) + len(rule_indices)
    return out


def preserve_small_noted_stack_hides(out):
    """Hide noted bait, energy potions, and pure essence stacks below 50."""
    rules = [
        'rule (name:"Fishing bait" && noted:true && quantity:<50) {hidden = true;}',
        'rule (name:"Energy potion*" && noted:true && quantity:<50) {hidden = true;}',
        'rule (name:"Pure essence" && noted:true && quantity:<50) {hidden = true;}',
    ]
    if any(out.count(rule) > 1 for rule in rules):
        raise ValueError("duplicate small noted-stack hide rule found")
    meta_starts = [i for i, line in enumerate(out) if line.strip() == "meta {"]
    if len(meta_starts) != 1:
        raise ValueError(f"expected one meta block, found {len(meta_starts)}")
    meta_end = next((i for i in range(meta_starts[0] + 1, len(out)) if out[i].strip() == "}"), None)
    if meta_end is None:
        raise ValueError("could not find end of meta block")

    present = [rule for rule in rules if rule in out]
    if present:
        raise ValueError("small noted-stack rules already present in transformation input")
    insert_at = meta_end + 1
    if insert_at < len(out) and not out[insert_at].strip():
        insert_at += 1
        out[insert_at:insert_at] = rules + [""]
    else:
        out[insert_at:insert_at] = [""] + rules + [""]
    stats["noted_stack_hide_rules"] = len(rules)
    return out


out = preserve_filter_brand(out)
out = preserve_user_settings(out)
out = preserve_requested_hidden_items(out)
out = preserve_bloodveld_head_show(out)
out = preserve_item_name_corrections(out)
out = preserve_seed_visibility(out)
out = preserve_combo_rune_visibility(out)
out = preserve_small_noted_stack_hides(out)

open(DST, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
print("stats:", stats)
print("output lines:", len(out), "src lines:", n)
