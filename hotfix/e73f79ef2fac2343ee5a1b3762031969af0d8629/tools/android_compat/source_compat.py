"""Code-shape based rewrites that bring older Sunrise native mod source to the current API.

Every scan here ignores comments and string literals where a brace, comma or bracket inside
them would change the count. Patterns that must read a literal (an id compared to a string)
mask comments only. No rule names a mod.
"""
import re

CODE_LITERAL = re.compile(
    r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\\n])'", re.S)
COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def mask_code(text: str) -> str:
    """Same-length copy with comments and literals blanked, newlines kept."""
    chars = list(text)
    for m in CODE_LITERAL.finditer(text):
        for i in range(m.start(), m.end()):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def mask_comments(text: str) -> str:
    """Same-length copy with comments blanked, literals kept (for id vs string patterns)."""
    chars = list(text)
    for m in COMMENTS.finditer(text):
        for i in range(m.start(), m.end()):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def matched(text: str, start: int, opening: str, closing: str) -> int:
    """Index just past the bracket that closes `text[start]` (depth counted on masked text)."""
    depth, i = 0, start
    while i < len(text):
        c = text[i]
        if c == opening:
            depth += 1
        elif c == closing:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def replace_masked(text: str, pattern: re.Pattern, repl, mask=mask_code) -> str:
    """Regex replace only at matches found on the masked text; `repl(match, original)` returns text."""
    masked = mask(text)
    out, pos = [], 0
    for m in pattern.finditer(masked):
        out.append(text[pos:m.start()])
        out.append(repl(m, text[m.start():m.end()]))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)


def split_params(params: str) -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in params:
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return parts


def top_level_field(body: str, start: int) -> int:
    """End index of an expression started at `start`, at a top-level comma or the body end."""
    masked = mask_code(body)
    depth, i = 0, start
    while i < len(masked):
        ch = masked[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            return i
        i += 1
    return len(masked)


def closure_field(body_orig: str, field: str):
    """(parameter names, expression) of `field: |params| expr` inside a codec literal."""
    body_mask = mask_code(body_orig)
    m = re.search(rf"\b{field}\s*:\s*\|([^|]*)\|", body_mask)
    if not m:
        return None, None
    params = [p.split(":")[0].strip() for p in split_params(body_orig[m.start(1):m.end(1)]) if p.strip()]
    start = m.end()
    end = top_level_field(body_orig, start)
    return params, body_orig[start:end].strip()


def wrap_ok_field(orig: str, field: str, kind: str) -> str:
    """One closure field of a codec literal: add `&CodecContext`, and `Some(..)` round encode."""
    masked = mask_code(orig)
    m = re.search(rf"(\b{field}\s*:\s*)\|([^|]*)\|", masked)
    if not m:
        return orig
    raw = [p for p in split_params(orig[m.start(2):m.end(2)]) if p.strip()]
    params = [p.split(":")[0].strip() for p in raw]
    if not params:
        raw = ["_v" if field == "encode" else "_c"]
        params = ["_v" if field == "encode" else "_c"]
    have_ctx = params[-1] in ("_ctx", "ctx", "cx")
    edits = []
    if field == "encode":
        if not have_ctx:
            if len(raw) >= 2:
                new_params = f"{raw[0]}, _ctx, {', '.join(raw[1:])}"
            elif kind == "sync":
                new_params = f"{raw[0]}, _ctx, _initial"
            else:
                new_params = f"{raw[0]}, _ctx"
            edits.append((m.start(2), m.end(2), new_params))
            # Wrap Ok(..) at the start of the closure expression, where it is a return value.
            om = re.search(r"Ok\s*\(", masked[m.end():])
            if om:
                op = m.end() + om.end()
                close = matched(orig, op - 1, "(", ")")
                if close <= len(orig):
                    inner = orig[op:close - 1]
                    if not re.match(r"\s*Some\s*\(", inner):
                        edits.append((op, op, "Some("))
                        edits.append((close - 1, close - 1, ")"))
    elif field == "decode":
        if not have_ctx:
            edits.append((m.start(2), m.end(2), f"{raw[0]}, _ctx"))
    for start, end, text in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        orig = orig[:start] + text + orig[end:]
    return orig


def fix_codec_literal(prefix: str, body: str, kind: str) -> str:
    body = wrap_ok_field(body, "encode", kind)
    body = wrap_ok_field(body, "decode", kind)
    return prefix + body


def rewrite_attachment_codecs(text: str) -> str:
    """Old attachment codec literals: closures take an extra context and encode returns Option."""
    sync_name = ("sunrise_mod_runtime::attachments::AttachmentSyncCodec"
                 if "sunrise_mod_runtime::attachments" in text and "mod_api::" not in text
                 else "mod_api::AttachmentSyncCodec")
    sync_mod = ("sunrise_mod_runtime::attachments"
                if sync_name.startswith("sunrise_mod_runtime") else "mod_api")
    sync_ty = f"{sync_mod}::AttachmentSyncCodec"

    # `.sync(AttachmentCodec { .. })` was a sync codec literal in the old API.
    text = replace_masked(
        text,
        re.compile(r"\.sync\s*\(\s*AttachmentCodec\s*\{"),
        lambda m, o: f".sync({sync_name} {{")

    masked = mask_code(text)
    out, pos = [], 0
    pattern = re.compile(r"\bAttachment(?:Sync)?Codec\s*\{")
    while True:
        m = pattern.search(masked, pos)
        if not m:
            out.append(text[pos:])
            break
        out.append(text[pos:m.start()])
        brace = m.end() - 1
        close = matched(masked, brace, "{", "}")
        if close > len(text) or not text[brace:close].endswith("}"):
            out.append(text[m.start():])
            break
        kind = "sync" if "SyncCodec" in m.group(0) else "disk"
        body = text[brace + 1:close - 1]
        # Only the two named fields are old-shape closures; leave other bodies alone.
        if re.search(r"\b(encode|decode)\s*:\s*\|", mask_code(body)):
            body = fix_codec_literal("", body, kind)
        out.append(text[m.start():m.end()] + body + "}")
        pos = close
    text = "".join(out)
    extra = []

    # A local `let codec = AttachmentCodec { .. }` cannot be captured by a fn-pointer field: give
    # the sync codec its own top-level functions with the same expressions.
    masked = mask_code(text)
    for idx, lm in enumerate(re.finditer(
            r"\blet\s+(?:mut\s+)?(\w+)\s*(?::[^=;]+)?=\s*AttachmentCodec\s*\{", masked)):
        name = lm.group(1)
        brace = lm.end() - 1
        close = matched(masked, brace, "{", "}")
        body = text[brace + 1:close - 1]
        enc_names, enc_expr = closure_field(body, "encode")
        dec_names, dec_expr = closure_field(body, "decode")
        if not enc_expr or not dec_expr:
            continue
        ev = enc_names[0] if enc_names else "__v"
        dv = dec_names[0] if dec_names else "__c"
        enc_fn = f"__starling_sync_encode_{idx}"
        dec_fn = f"__starling_sync_decode_{idx}"
        extra.append(
            f"\n#[allow(dead_code)]\nfn {enc_fn}({ev}: &{sync_mod}::Compound, __ctx: &{sync_mod}::CodecContext, "
            f"_initial: bool) -> Result<Option<{sync_mod}::Compound>, {sync_mod}::AttachmentError> {{ {enc_expr} }}\n"
            f"#[allow(dead_code)]\nfn {dec_fn}({dv}: &{sync_mod}::Compound, __ctx: &{sync_mod}::CodecContext) "
            f"-> Result<{sync_mod}::Compound, {sync_mod}::AttachmentError> {{ {dec_expr} }}\n")
        arm = f"{sync_ty} {{ encode: {enc_fn}, decode: {dec_fn} }}"
        text = replace_masked(text, re.compile(rf"\.sync\s*\(\s*{re.escape(name)}\s*\)"),
                              lambda m, o, arm=arm: f".sync({arm})")

    # A const/static codec is an item, so a closure over it captures nothing and coerces.
    masked = mask_code(text)
    for name in sorted(set(re.findall(
            r"\b(?:const|static)\s+(?:mut\s+)?(\w+)\s*:[^=;]+=\s*AttachmentCodec\b", masked))):
        arm = (f"{sync_ty} {{ encode: |__v, __cx, _| ({name}.encode)(__v, __cx), "
               f"decode: |__c, __cx| ({name}.decode)(__c, __cx) }}")
        text = replace_masked(text, re.compile(rf"\.sync\s*\(\s*{re.escape(name)}\s*\)"),
                              lambda m, o, arm=arm: f".sync({arm})")
    return text + "".join(extra)


ID_ARG = r"(?:&{0,2}\*?[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)"


def rewrite_sunrise_ids(text: str) -> str:
    """Old `.id(host)` returned a plain string; now it is an `Option` (`RegistryName` or `&str`)."""
    comments_masked = mask_comments(text)
    out, pos = [], 0
    text = text.replace('.as_deref().unwrap_or("")', '.map(|__id| __id.to_string()).unwrap_or_default()')
    patterns = [
        (re.compile(rf"(\.id\(\s*{ID_ARG}\s*\))\s*\.unwrap_or_default\(\)"),
         lambda m, o: f"{m.group(1)}.as_deref().unwrap_or(\"\")"),
        (re.compile(rf"(\.id\(\s*{ID_ARG}\s*\))\s*\.as_str\(\)"),
         lambda m, o: f"{m.group(1)}.as_deref().unwrap_or(\"\")"),
        (re.compile(rf"(\.id\(\s*{ID_ARG}\s*\))\s*(==|!=)\s*(\"(?:\\.|[^\"\\])*\")"),
         lambda m, o: f"{m.group(1)}.as_deref() {m.group(2)} Some({m.group(3)})"),
        (re.compile(r"map_or\(\s*String::new\(\)\s*,\s*\|(\w+)\|\s*(\w+\.id\([^)]*\))\s*\)"),
         lambda m, o: f"map_or(String::new(), |{m.group(1)}| {m.group(2)}.map(|__id| __id.to_string()).unwrap_or_default())"),
        (re.compile(rf"(\blet\s+\w+\s*(?::[^=]+)?=\s*[^;\n]*?\.id\(\s*{ID_ARG}\s*\))(\s*;)"),
         lambda m, o: f"{m.group(1)}.map(|__id| __id.to_string()).unwrap_or_default(){m.group(2)}"),
        (re.compile(rf"(?<![.\w])(==|!=)\s*([A-Za-z_][\w.?()&*]*\.id\(\s*{ID_ARG}\s*\))(?!\s*\.(?:as_|unwrap|map|is_|to_|and_then|or_))"),
         lambda m, o: f"{m.group(1)} {m.group(2)}.as_deref().unwrap_or(\"\")"),
        (re.compile(rf"(?<![&\w])&([A-Za-z_][\w.?()&*]*\.id\(\s*{ID_ARG}\s*\))(?!\s*\.(?:as_|unwrap|map|is_|to_|and_then|or_))"),
         lambda m, o: f"{m.group(1)}.as_deref().unwrap_or(\"\")"),
        (re.compile(rf"(\.id\(\s*{ID_ARG}\s*\))\s*\.map\(\s*str::to_owned\s*\)"),
         lambda m, o: f"{m.group(1)}.map(|__id| __id.to_string())"),
        (re.compile(rf"\.(map|and_then)\(\|(\w+)\|\s*\2\.id\(\s*({ID_ARG})\s*\)\s*\)"),
         lambda m, o: f".and_then(|{m.group(2)}| {m.group(2)}.id({m.group(3)}).map(|__id| __id.to_string()))"),
    ]
    for pat, fn in patterns:
        def repl(m, _orig, fn=fn):
            return fn(m, text[m.start():m.end()])
        masked_now = mask_comments(text)
        # Apply only spans whose masked text still matches (patterns with quotes survive comment masking).
        matches = [m for m in pat.finditer(masked_now)]
        if not matches:
            continue
        pieces, at = [], 0
        for m in matches:
            pieces.append(text[at:m.start()])
            pieces.append(repl(m, text[m.start():m.end()]))
            at = m.end()
        pieces.append(text[at:])
        text = "".join(pieces)
    return text


def rewrite_creative_tab(text: str) -> str:
    """Old creative-tab edit handle (`event.edit`) over this API's `event.output`."""
    if "CreativeTabEdit" not in text and "event.edit" not in text and ".edit" not in text:
        return text
    if "BuildCreativeModeTabContentsEvent" not in text and "CreativeTabEdit" not in text:
        return text
    out = re.sub(r"\bevent\s*\.\s*edit\b", "event.output", text)
    out = re.sub(r"(\b\w+)\s*\.\s*edit\b(?=\s*\.\s*(?:remove_if|insert|remove))", r"\1.output", out)
    # Old `remove_if(host, visibility, |s| ...)`; new `remove_if(visibility, &mut |s| ...)`.
    out = re.sub(r"\.remove_if\s*\(\s*[A-Za-z_]\w*\s*,\s*", ".remove_if(", out)
    out = re.sub(r"(\.remove_if\s*\(\s*[^,]+,\s*)(\|)", r"\1&mut \2", out)
    # Old `CreativeTabEdit` parameter and `insert(host, ...)`.
    out = re.sub(r"\bedit\s*:\s*(?:mod_api::)?CreativeTabEdit\b", "edit: &mut dyn mod_api::CreativeTabOutput", out)
    out = re.sub(r"(\bedit\s*\.\s*insert\s*\(\s*)[A-Za-z_]\w*\s*,\s*", r"\1", out)
    out = re.sub(r"hand::is\(host,\s*s,\s*([^)]+)\)", r"s.project().is_some_and(|__s| hand::is(host, &__s, \1))", out)
    return out


def _impl_blocks(text: str, trait: str):
    """Yield (type, open_brace, end, methods) for `impl <trait> for <Type> { ... }`."""
    masked = mask_code(text)
    pat = re.compile(rf"\bimpl\s+{re.escape(trait)}\s+for\s+(\w+)\s*\{{")
    for m in pat.finditer(masked):
        open_brace = m.end() - 1
        end = matched(masked, open_brace, "{", "}")
        body = masked[open_brace:end]
        methods = []
        depth, i, head_re = 0, 0, re.compile(r"\bfn\s+(\w+)\s*\(")
        while i < len(body):
            ch = body[i]
            if ch == "{":
                depth += 1; i += 1; continue
            if ch == "}":
                depth -= 1; i += 1; continue
            if depth == 1:
                hm = head_re.match(body, i)
                if hm and (i == 0 or body[i - 1] in "\n \t"):
                    sig_close = matched(body, hm.end() - 1, "(", ")")
                    brace = body.find("{", sig_close)
                    if brace != -1:
                        mend = matched(body, brace, "{", "}")
                        methods.append((hm.group(1), open_brace + i, open_brace + brace, open_brace + mend))
                        i = mend
                        continue
            i += 1
        yield m.group(1), open_brace, end, methods


def rewrite_legacy_parts(text: str) -> str:
    """Old menu/block-entity parts: move removed screen methods to compat and register old screens."""
    if "MenuPart" not in text and "BlockEntityPart" not in text:
        return text
    moved_menu = []  # method source for MenuPart impl
    screen_types = {}
    # Move old screen methods out of MenuPart impls into OldMenuScreen impls.
    for typ, open_brace, end, methods in reversed(list(_impl_blocks(text, "MenuPart"))):
        screen_names = ("screen", "screen_draw", "screen_click", "screen_tooltip")
        moves = [m for m in methods if m[0] in screen_names]
        if not moves:
            continue
        screen_types[typ] = True
        pieces = []
        for name, start, brace, mend in reversed(moves):
            # include leading indentation on the method's line
            line_start = text.rfind("\n", 0, start) + 1
            snippet = text[line_start:mend]
            pieces.append((line_start, mend, snippet))
        for start, mend, _ in pieces:
            text = text[:start] + text[mend:]
            end -= (mend - start)
        block = "\n#[allow(dead_code)]\nimpl crate::starling_compat::OldMenuScreen for " + typ + " {\n"
        for _, _, snippet in reversed(pieces):
            block += snippet + "\n"
        block += "}\n"
        text = text[:end] + block + text[end:]
    # Adapt old BlockEntityPart methods: keep their bodies as `__old_*` helpers and add new-shaped adapters.
    text = re.sub(r"\bfn block_entity_ticks?(?=\(&self,\s*\w+\s*:\s*&mut\s+dyn\s+ServerHost)", "fn __old_block_entity_tick", text)
    text = re.sub(r"\bfn menu_button(?=\(&self,\s*\w+\s*:\s*&mut\s+dyn\s+ServerHost)", "fn __old_menu_button", text)
    # Old `use_without_item(host, event)` becomes the new `use_without_item(HostSide, event)`.
    text = re.sub(r"(fn use_without_item\(&self,\s*)(\w+)(\s*:\s*)&mut\s+dyn\s+ServerHost",
                  r"\1\2\3 HostSide", text)
    # Insert the HostSide unwrap at the start of each adapted method body.
    masked = mask_code(text)
    for fm in re.finditer(r"\bfn\s+use_without_item\s*\(", masked):
        brace = masked.find("{", fm.end())
        if brace < 0:
            continue
        close = matched(masked, brace, "{", "}")
        head = text[:brace]
        # only patch if the signature now uses HostSide
        if "HostSide" not in text[fm.start():brace]:
            continue
        pm = re.search(r"fn use_without_item\(&self,\s*(\w+)\s*:\s*HostSide", text[fm.start():brace])
        if not pm:
            continue
        pname = pm.group(1)
        insert = ("\n        let " + pname + " = match " + pname +
                  " { HostSide::Server(host) => host, _ => return None };\n")
        text = text[:brace + 1] + insert + text[brace + 1:]
        masked = mask_code(text)
    # Inject adapters into BlockEntityPart impls that kept an old helper.
    for typ, open_brace, end, methods in reversed(list(_impl_blocks(text, "BlockEntityPart"))):
        body = text[open_brace:end]
        adapters = []
        if "__old_block_entity_tick" in body:
            adapters.append(
                "    fn block_entity_tick(&self, event: &mut mod_api::BlockEntityTickEvent<'_>) {\n"
                "        let mut __old_event = crate::starling_compat::old_block_entity_tick_event(event);\n"
                "        let __host = event.subject.host();\n"
                "        self.__old_block_entity_tick(__host, &mut __old_event);\n"
                "        crate::starling_compat::write_back_old_block_entity_tick_event(event, &__old_event);\n"
                "    }\n")
        if "__old_menu_button" in body:
            adapters.append(
                "    fn menu_button(&self, event: &mut mod_api::MenuButtonEvent<'_>) {\n"
                "        let mut __old_event = crate::starling_compat::old_menu_button_event(event);\n"
                "        let __host = event.subject.host();\n"
                "        self.__old_menu_button(__host, &mut __old_event);\n"
                "        crate::starling_compat::write_back_old_menu_button_event(event, &__old_event);\n"
                "    }\n")
        if adapters:
            # insert before the closing brace of the impl
            text = text[:end - 1] + "\n" + "".join(adapters) + text[end - 1:]
    # Old block-entity sync calls and field-style nbt access.
    text = re.sub(r"\w+\.block_entity_sync\((\w+)\)", "crate::starling_compat::sync_old_block_entity(host, event)", text)
    text = re.sub(r"\.entity\.nbt\b(?!\()", ".entity.nbt()", text)
    if screen_types:
        # Register a compat screen factory after each matching `r.menu_part(MENU, TYPE);`.
        for typ in screen_types:
            pat = re.compile(rf"(\b\w+\s*\.\s*menu_part\s*\(\s*([^,]+?)\s*,\s*{re.escape(typ)}\s*\)\s*;)")
            text = pat.sub(
                lambda m: m.group(1) + f"\n    let _ = {m.group(0).split('.')[0].strip()}.register_menu_screen({m.group(2)}, std::sync::Arc::new(crate::starling_compat::old_menu_screen_factory({typ})));",
                text)
    return text


def strip_dangling_docs(text: str) -> str:
    """Drop doc-comment lines left before a closing brace after methods were removed/moved."""
    pattern = re.compile(r"(?m)^[ \t]*///[^\n]*\n(?:[ \t]*\n)*(?=[ \t]*\})")
    prev = None
    while prev != text:
        prev = text
        text = pattern.sub("", text)
    return text


def _method_snippet(text: str, start: int, mend: int) -> tuple[int, str]:
    """Include contiguous doc comments directly above a method in its moved snippet."""
    line_start = text.rfind("\n", 0, start) + 1
    pos = line_start
    while pos > 0:
        prev_end = pos - 1
        prev_start = text.rfind("\n", 0, prev_end) + 1
        line = text[prev_start:prev_end].strip()
        if line.startswith("///") or line.startswith("#["):
            pos = prev_start
            line_start = prev_start
        else:
            break
    return line_start, text[line_start:mend]


def extract_menu_clicked(text: str) -> tuple[str, str | None]:
    """Take a global `Hooks::menu_clicked` method out of impl Hooks, for a MenuPart impl."""
    m = re.search(r"\bimpl\s+Hooks\s+for\s+\w+\s*\{", mask_code(text))
    if not m:
        return text, None
    open_brace = m.end() - 1
    end = matched(mask_code(text), open_brace, "{", "}")
    body = text[open_brace:end]
    masked = mask_code(body)
    head_re = re.compile(r"\bfn\s+menu_clicked\s*\(")
    depth, i = 0, 0
    while i < len(masked):
        ch = masked[i]
        if ch == "{":
            depth += 1; i += 1; continue
        if ch == "}":
            depth -= 1; i += 1; continue
        if depth == 1:
            hm = head_re.match(masked, i)
            if hm and (i == 0 or masked[i - 1] in "\n \t"):
                sig_close = matched(masked, hm.end() - 1, "(", ")")
                brace = masked.find("{", sig_close)
                if brace != -1:
                    mend = matched(masked, brace, "{", "}")
                    abs_start = open_brace + i
                    line_start, snippet = _method_snippet(text, abs_start, open_brace + mend)
                    snippet = re.sub(r"(&mut\s+MenuClickedEvent)(?!\s*<)", r"\1<'_>", snippet)
                    text = text[:line_start] + text[open_brace + mend:]
                    return text, snippet
        i += 1
    return text, None


def append_menu_clicked(text: str, snippet: str) -> str:
    """Insert a moved global menu_clicked into the first MenuPart impl of this file."""
    impls = list(_impl_blocks(text, "MenuPart"))
    if not impls:
        return text
    _, _, mend, _ = impls[0]
    body = snippet
    # Make crate-root helper modules resolvable in the new module.
    fm = re.search(r"\{\s*\n?", body)
    if fm and "use crate::*;" not in body:
        body = body[:fm.end()] + "\n        use crate::*;\n" + body[fm.end():]
    return text[:mend - 1] + "\n" + body + "\n" + text[mend - 1:]


def clean_imports(text: str) -> str:
    """Remove repeated names in `use mod_api::{...}` lists after renamed imports collapse."""
    def fix(m):
        body = m.group(2)
        parts, depth, cur = [], 0, []
        for ch in body:
            if ch in "([{<":
                depth += 1
            elif ch in ")]}>":
                depth -= 1
            if ch == "," and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        if "".join(cur).strip():
            parts.append("".join(cur).strip())
        removed = {"RunModCommandEvent", "GuiDraw", "Screen", "ScreenClickEvent", "ScreenDrawEvent",
                   "ScreenEvent", "ScreenTooltipEvent", "MenuClosedEvent", "EntityTickListenedEvent"}
        seen, keep = set(), []
        for part in parts:
            key = " ".join(part.split())
            if not key or key in seen or key in removed:
                continue
            seen.add(key)
            keep.append(part)
        return m.group(1) + ", ".join(keep) + m.group(3)
    return re.sub(r"(use\s+mod_api::\{)([^}]*)(\})", fix, text)


def rewrite_legacy_hooks(text: str) -> str:
    """Old Sunrise `impl Hooks` shape: removed hooks, changed host params, added Flow returns."""
    text = re.sub(r"\bTabCompleteEvent<'_>", "TabCompleteEvent<'_, '_>", text)
    text = re.sub(r"\bLivingBreatheEvent<'_>", "LivingBreatheEvent", text)
    m = re.search(r"\bimpl\s+Hooks\s+for\s+\w+\s*\{", mask_code(text))
    if not m:
        return text
    open_brace = m.end() - 1
    impl_end = matched(mask_code(text), open_brace, "{", "}")
    body = text[open_brace:impl_end]
    masked = mask_code(body)
    # Find depth-1 methods inside the impl.
    methods = []
    depth, i = 0, 0
    head_re = re.compile(r"\bfn\s+(\w+)\s*\(")
    while i < len(masked):
        ch = masked[i]
        if ch == "{":
            depth += 1
            i += 1
            continue
        if ch == "}":
            depth -= 1
            i += 1
            continue
        if depth == 1:
            hm = head_re.match(masked, i)
            if hm and (i == 0 or masked[i - 1] in "\n \t"):
                sig_close = matched(masked, hm.end() - 1, "(", ")")
                brace = masked.find("{", sig_close)
                if brace != -1:
                    end = matched(masked, brace, "{", "}")
                    methods.append((hm.group(1), i, brace, end))
                    i = end
                    continue
        i += 1
    edits = []
    obsolete = {"run_mod_command", "menu_closed", "entity_tick_listened"}
    for name, start, brace, end in reversed(methods):
        head = body[start:brace]
        if name in obsolete:
            edits.append((start, end, ""))
            continue
        new_head = head
        if name == "menu_clicked":
            if "->" not in new_head:
                new_head = re.sub(r"\)\s*$", ") -> mod_api::Flow ", new_head)
                # body ended with `}`; add a Flow::Continue before it
                edits.append((start, brace, new_head))
                edits.append((end - 1, end - 1, "        ::mod_api::Flow::Continue\n    "))
                continue
        if name in ("entity_leave_level",):
            pm = re.search(r"(\w+)\s*:\s*&mut\s+dyn\s+ServerHost", new_head)
            if pm:
                pname = pm.group(1)
                new_head = new_head[:pm.start()] + f"{pname}: HostSide" + new_head[pm.end():]
                if pname != "_":
                    ret_flow = "->" in new_head
                    ret = "mod_api::Flow::Continue" if ret_flow else ""
                    enter = f"let {pname} = match {pname} {{ HostSide::Server(host) => host, _ => return {ret} }};\n"
                    edits.append((start, brace, new_head))
                    edits.append((brace + 1, brace + 1, "\n        " + enter))
                    continue
        if name == "living_breathe":
            new_head = new_head.replace("&dyn LoopContext", "&mut dyn ServerHost")
            new_head = new_head.replace("fn living_breathe(&self, _: &mut dyn ServerHost, event",
                                       "fn living_breathe(&self, host: &mut dyn ServerHost, event")
        if new_head != head:
            edits.append((start, brace, new_head))
    for start, end, replacement in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        body = body[:start] + replacement + body[end:]
    body = re.sub(r"\baquatic::breathe\s*\(\s*event\s*\)", "aquatic::breathe(host, event)", body)
    return text[:open_brace] + body + text[impl_end:]


def rewrite_old_commands(text: str) -> str:
    """Old `Vec<Command>` registration plus `run_mod_command` hook into per-command executors."""
    if "RunModCommandEvent" not in text and "commands: &mut Vec<Command>" not in text:
        return text
    # Drop removed import names; starling_compat now supplies RunModCommandEvent.
    text = re.sub(r"(use\s+mod_api::\{)([^}]*)(\})",
                  lambda m: m.group(1) + re.sub(r"\s*\bRunModCommandEvent\s*,?", lambda x: "," if x.group(0).strip().endswith(",") and not x.group(0).strip().startswith(",") else "", m.group(2)) + m.group(3),
                  text, count=1)
    # Clean doubled commas / trailing comma before }.
    def clean_use(m):
        inner = re.sub(r",\s*,", ",", m.group(2))
        inner = re.sub(r",\s*$", "", inner)
        return m.group(1) + inner + m.group(3)
    text = re.sub(r"(use\s+mod_api::\{)([^}]*)(\})", clean_use, text)
    if "commands: &mut Vec<Command>" not in text:
        return text
    # Find local handler taking RunModCommandEvent, if present.
    hm = re.search(r"\bfn\s+(\w+)\s*\([^)]*RunModCommandEvent", text)
    handler = hm.group(1) if hm else None
    text = re.sub(r"commands\s*:\s*&mut\s+Vec<Command>",
                  "commands: &mut Vec<mod_api::CommandRegistration>", text)
    if not handler:
        return text
    masked = mask_code(text)
    pat = re.compile(r"commands\s*\.\s*push\s*\(")
    pos = 0
    while True:
        m = pat.search(masked, pos)
        if not m:
            break
        open_p = m.end() - 1
        close_p = matched(masked, open_p, "(", ")")
        inner = text[m.end():close_p - 1].strip()
        if not inner.startswith("Command::op"):
            pos = close_p
            continue
        repl = (f"commands.push({inner}.executes(|host, source, invocation| {{\n"
                f"            let event = crate::starling_compat::old_command_event(invocation, source);\n"
                f"            if {handler}(host, &event) {{ Ok(1) }} else {{ Ok(0) }}\n"
                f"        }}))")
        # Preserve trailing semicolon/formatting by replacing the call expression only.
        text = text[:m.start()] + repl + text[close_p:]
        masked = mask_code(text)
        pos = m.start() + len(repl)
    return text


def _parse_old_static(body: str) -> dict:
    fields = {}
    # Comments blanked, strings kept: the field-name regex must stop before a string value.
    masked = mask_comments(body)
    for name in ("namespace", "name", "default", "codec", "copy_on_death", "sync"):
        m = re.search(rf"\b{name}\s*:\s*", masked)
        if not m:
            continue
        start = m.end()
        end = top_level_field(body, start)
        fields[name] = body[start:end].strip()
    return fields


def _fn_arity(text: str, path: str) -> int | None:
    name = path.split("::")[-1].strip()
    if not re.fullmatch(r"\w+", name):
        return None
    m = re.search(rf"\bfn\s+{re.escape(name)}\s*\(([^)]*)\)", text)
    if not m:
        return None
    params = [p for p in split_params(m.group(1)) if p.strip()]
    return len(params)


def rewrite_old_attachments_file(text: str) -> str:
    """Old static `AttachmentType` declarations and their string registration, to this API's
    descriptor + key model through the small `OldAttachment` shim in starling_compat."""
    # Imports of names this API does not export from mod_api.
    text = re.sub(r"(use\s+mod_api::\{[^}]*?)\bAttachmentType\s*,\s*", r"\1", text, flags=re.S)
    text = re.sub(r"(use\s+mod_api::\{[^}]*?),\s*AttachmentType\b", r"\1", text, flags=re.S)
    text = re.sub(r"^\s*use\s+(?:mod_api::)?AttachmentType\s*;\s*\n", "", text, flags=re.M)
    text = re.sub(r"(use\s+mod_api::\{[^}]*?)\bPayloadCodec\s*,\s*", r"\1", text, flags=re.S)
    text = re.sub(r"(use\s+mod_api::\{[^}]*?),\s*PayloadCodec\b", r"\1", text, flags=re.S)
    text = re.sub(r"^\s*use\s+mod_api::PayloadCodec\s*;\s*\n", "", text, flags=re.M)
    text = re.sub(r"#\[derive\(\s*PayloadCodec\s*\)\]", "#[derive(mod_api::Wire)]", text)
    text = text.replace("BlockEntityTicksEvent", "BlockEntityTickEvent")

    extra = []
    regs = {}
    masked = mask_code(text)
    out, pos, idx = [], 0, 0
    head_pat = re.compile(r"\bstatic\s+(\w+)\s*:\s*(?:mod_api::)?AttachmentType\s*<")
    for hm in head_pat.finditer(masked):
        if hm.start() < pos:
            continue
        # Balance the type's angle brackets (the type can hold `[i32; 3]`, `Vec<Option<T>>`, ...).
        angle_open = hm.end() - 1
        depth, i = 0, angle_open
        while i < len(masked):
            if masked[i] == "<":
                depth += 1
            elif masked[i] == ">":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if i >= len(masked):
            continue
        ty = text[angle_open + 1:i].strip()
        rest = re.match(r"\s*=\s*(?:mod_api::)?AttachmentType\s*\{", masked[i + 1:])
        if not rest:
            continue
        brace = i + 1 + rest.end() - 1
        close = matched(masked, brace, "{", "}")
        if close > len(text) or not text[brace:close].endswith("}"):
            continue
        out.append(text[pos:hm.start()])
        body = text[brace + 1:close - 1]
        name = hm.group(1)
        fields = _parse_old_static(body)
        ns = fields.get("namespace", '""').strip().strip('"')
        nm = fields.get("name", '""').strip().strip('"')
        att_id = f"{ns}:{nm}"
        default = fields.get("default", "Default::default").strip()
        copy_on_death = fields.get("copy_on_death", "false").strip() == "true"
        sync = fields.get("sync", "false").strip() == "true"
        codec_field = fields.get("codec", "None").strip()
        codec_expr = "None"
        if codec_field.startswith("Some") and "AttachmentCodec" in codec_field:
            brace_c = codec_field.index("{")
            close_c = matched(mask_code(codec_field), brace_c, "{", "}")
            cb = codec_field[brace_c + 1:close_c - 1]
            cm = mask_code(cb)

            def codec_piece(which: str):
                fm = re.search(rf"\b{which}\s*(?::\s*)?", cm)
                if not fm:
                    return None, None
                if cb[fm.start():fm.end()].strip().endswith(":"):
                    start = fm.end()
                    end = top_level_field(cb, start)
                    expr = cb[start:end].strip()
                else:
                    expr = which
                return expr, fm

            enc_expr, _ = codec_piece("encode")
            dec_expr, _ = codec_piece("decode")
            efn = f"__starling_old_encode_{idx}"
            dfn = f"__starling_old_decode_{idx}"
            sfn = f"__starling_old_sync_encode_{idx}"
            if enc_expr is not None and dec_expr is not None:
                closure = re.match(r"^\s*\|([^|]*)\|", enc_expr)
                if closure or enc_expr == "encode" or re.fullmatch(r"[\w:]+", enc_expr):
                    if closure:
                        extra.append(
                            f"\n#[allow(dead_code)]\nfn {efn}(__v: &{ty}, __ctx: &mod_api::CodecContext) "
                            f"-> Result<Option<mod_api::Compound>, mod_api::AttachmentError> {{ "
                            f"let __r: Result<mod_api::Compound, mod_api::AttachmentError> = ({enc_expr})(__v); __r.map(Some) }}\n")
                    else:
                        arity = _fn_arity(text, enc_expr)
                        if arity == 2:
                            extra.append(f"\n#[allow(dead_code)]\nconst {efn}: fn(&{ty}, &mod_api::CodecContext) -> Result<Option<mod_api::Compound>, mod_api::AttachmentError> = {enc_expr};\n")
                        else:
                            extra.append(
                                f"\n#[allow(dead_code)]\nfn {efn}(__v: &{ty}, __ctx: &mod_api::CodecContext) "
                                f"-> Result<Option<mod_api::Compound>, mod_api::AttachmentError> {{ ({enc_expr})(__v).map(Some) }}\n")
                    closure_d = re.match(r"^\s*\|([^|]*)\|", dec_expr)
                    if closure_d:
                        extra.append(
                            f"\n#[allow(dead_code)]\nfn {dfn}(__c: &mod_api::Compound, __ctx: &mod_api::CodecContext) "
                            f"-> Result<{ty}, mod_api::AttachmentError> {{ ({dec_expr})(__c) }}\n")
                    else:
                        arity = _fn_arity(text, dec_expr)
                        if arity == 2:
                            extra.append(f"\n#[allow(dead_code)]\nconst {dfn}: fn(&mod_api::Compound, &mod_api::CodecContext) -> Result<{ty}, mod_api::AttachmentError> = {dec_expr};\n")
                        else:
                            extra.append(
                                f"\n#[allow(dead_code)]\nfn {dfn}(__c: &mod_api::Compound, __ctx: &mod_api::CodecContext) "
                                f"-> Result<{ty}, mod_api::AttachmentError> {{ ({dec_expr})(__c) }}\n")
                    codec_expr = (f"Some(mod_api::AttachmentCodec {{ encode: {efn}, decode: {dfn} }})")
                    if sync:
                        extra.append(
                            f"\n#[allow(dead_code)]\nfn {sfn}(__v: &{ty}, __ctx: &mod_api::CodecContext, _initial: bool) "
                            f"-> Result<Option<mod_api::Compound>, mod_api::AttachmentError> {{ ({efn})(__v, __ctx) }}\n")
        replacement = (f"static {name}: crate::starling_compat::OldAttachment<{ty}> = "
                       f"crate::starling_compat::OldAttachment {{ id: \"{att_id}\", default: {default}, "
                       f"copy_on_death: {str(copy_on_death).lower()}, sync: {str(sync).lower()} }}")
        out.append(replacement)
        pos = close
        regs[att_id] = (name, codec_expr)
        idx += 1
    out.append(text[pos:])
    text = "".join(out)

    for att_id, (name, codec_expr) in regs.items():
        pat = re.compile(rf"(\b\w+)\s*\.\s*register_attachment_type\s*\(\s*\"{re.escape(att_id)}\"\s*(?:,[^)]*)?\)")
        text = replace_masked(
            text, pat,
            lambda m, o, name=name, codec_expr=codec_expr:
            f"crate::starling_compat::register_old_attachment(&mut *{m.group(1)}, &{name}, {codec_expr})",
            mask=mask_comments)

    # Old joined-entity event had `entity: u32`; it is `subject: EntityRef` now. Change it only
    # inside the `entity_join_level` hook body, not in other hook events that still have `entity`.
    if "EntityJoinLevelEvent" in text:
        masked_now = mask_code(text)
        for fm in re.finditer(r"\bfn\s+entity_join_level\s*\(", masked_now):
            brace = masked_now.find("{", fm.end())
            if brace < 0:
                continue
            close = matched(masked_now, brace, "{", "}")
            body = text[brace:close]
            fixed = re.sub(r"\bevent\.entity\b", "event.subject.id()", body)
            text = text[:brace] + fixed + text[close:]
    return text + "".join(extra)


def rewrite_aquatic_breathe(text: str) -> str:
    if "pub(crate) fn breathe(event: &mut LivingBreatheEvent)" not in text:
        return text
    text = text.replace("pub(crate) fn breathe(event: &mut LivingBreatheEvent)",
                        "pub(crate) fn breathe(host: &mut dyn ServerHost, event: &mut LivingBreatheEvent)")
    text = text.replace("if of(event.kind).is_some() {",
                        "if event.entity.kind(host).and_then(|k| k.id(host)).is_some_and(|k| of(k).is_some()) {")
    return text


def rewrite_mob_each_ticked(text: str) -> str:
    if "for (&entity, &kind) in event.entities.iter().zip(event.kinds) {" not in text:
        return text
    text = text.replace(
        "for (&entity, &kind) in event.entities.iter().zip(event.kinds) {",
        "let entity = event.entity;\n    let kind = event.kind.id(host).map(|__id| __id.to_string()).unwrap_or_default();\n    {")
    text = text.replace("pub kind: &'a str,", "pub kind: String,")
    return text


def rewrite_bestiary_tick(text: str) -> str:
    if "pub fn tick(host: &mut dyn ServerHost, dimension: &str, entity: u32, kind: &str)" not in text:
        return text
    text = text.replace("pub fn tick(host: &mut dyn ServerHost, dimension: &str, entity: u32, kind: &str)",
                        "pub fn tick(host: &mut dyn ServerHost, dimension: &str, entity: mod_api::EntityRef, kind: String)")
    text = text.replace("ticks.entry(entity)", "ticks.entry(entity.id())")
    text = text.replace("if !(species.wild)(entity) {", "if !(species.wild)(entity.id()) {")
    text = text.replace("colours::look(entity)", "colours::look(entity.id())")
    text = text.replace("host.entity(entity)", "host.entity(entity.id())")
    return text


def rewrite_pack_comparisons(text: str) -> str:
    if "cursor.extract" not in text and "cursor.insert" not in text:
        return text
    lines = text.splitlines(keepends=True)
    out = []
    for line in lines:
        if "cursor.extract" in line or "cursor.insert" in line:
            line = line.replace("old.count()", "Ok(old.count())")
            line = line.replace("new.count()", "Ok(new.count())")
        out.append(line)
    return "".join(out)
