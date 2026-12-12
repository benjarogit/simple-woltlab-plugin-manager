# Language XML (`language/*.xml`)

So translations work on package update and at runtime. Common pitfalls from reviews and WoltLab 6.2.x.

## Language item values

Keep labels in the item itself or pass the translated label as a template variable.
A nested `{lang}` call fails the build and validation, including calls with
attributes or multiline CDATA. This rule applies to direct categories and
categories inside `<import>`. XML comments and deletion entries supply no
translated text. The check ignores examples inside `{literal}…{/literal}` and
template comments. Calls in ordinary template files remain valid.

`python3 tools/check-language-integrity.py /path/to/plugin` reports the file,
the opening line of the item and its key. The standalone checker writes findings
to standard output. The build and validation commands turn those findings into
errors. Malformed XML and files containing a DOCTYPE are reported as unreadable.

## Category ↔ item name (required)

On import, WoltLab checks each `<item>` against its parent `<category>` (`LanguageEditor::validateItemName`).

**Rule:** An item’s `name` must

- match the category name exactly, **or**
- start with `CategoryName.`.

```xml
<!-- OK -->
<category name="myapp.topLinks">
  <item name="myapp.topLinks.byViews"><![CDATA[…]]></item>
</category>

<!-- ERROR on update — item does not belong to category -->
<category name="myapp.demo">
  <item name="myapp.topLinks.byViews"><![CDATA[…]]></item>
</category>
```

**ACP symptom:** `InvalidArgumentException` — *The variable “myapp.topLinks.byViews” does not belong to category “myapp.demo”.*

**Fix options:**

1. Move the item to the correct category (`myapp.topLinks.*` → `<category name="myapp.topLinks">`).
2. Rename the key if it belongs to the demo category (`myapp.demo.topLinks.byViews`).

Update the key name in templates/PHP accordingly.

## Formal vs informal German (Sie / Du)

WoltLab supports both tones in one string:

```xml
<item name="myapp.action.save"><![CDATA[{if LANGUAGE_USE_INFORMAL_VARIANT}Speichere{else}Speichern Sie{/if}]]></item>
```

Do not use `variant="informal"` on `<item>` — it is not in language.xsd (`check-language-integrity.py`).

**Tone consistency:** `check-language-address.py` warns heuristically when `de.xml` clearly mixes **Sie** and **Du** (without the variant IF). Warning only — not a build failure. Unify the tone or use the IF pattern.

```bash
python3 tools/check-language-address.py /path/to/plugin
```

## Implicit PIP language keys (options / group permissions / ACP menu)

`option.xml`, `userGroupOption.xml`, and `acpMenu.xml` create language keys **from `name` attributes** — they often never appear in PHP/template code. `check-language-keys.py` (code usage) therefore cannot find them.

Examples (per WoltLab docs):

| PIP | Key pattern |
|-----|-------------|
| `userGroupOption` category `user.foo` | `wcf.acp.group.option.category.user.foo` |
| `userGroupOption` option `user.foo.canBar` | `wcf.acp.group.option.user.foo.canBar` |
| `option` category / option | `wcf.acp.option.category.…` / `wcf.acp.option.…` |
| `acpMenu` | Key = menu item `name` (e.g. `myapp.acp.menu.link.…`) |

If the key is missing, the ACP shows the **raw key** (e.g. as a tab title in group permissions).

```bash
python3 tools/check-language-pip-keys.py /path/to/plugin
```

Registry: `language-pip-keys` (**warn**). Re-declaring a category that already exists in Core can cause a false positive — only declare categories your plugin actually introduces.

## Check before build

```bash
python3 tools/check-language-categories.py /path/to/plugin
python3 tools/check-language-pip-keys.py /path/to/plugin
```

Runs automatically in:

- `./tools/build.sh` (aborts the build)
- `./tools/validate-plugin.sh` (error, no release)

## Further rules (WoltLab docs)

- Category: 2–3 segments, alphanumeric, separated by `.`
- Item: at least 3 segments
- Text in `<![CDATA[…]]>`, no `{lang}` inside items

See also the official [language PIP](https://docs.woltlab.com/6.2/package/pip/language/) documentation.
