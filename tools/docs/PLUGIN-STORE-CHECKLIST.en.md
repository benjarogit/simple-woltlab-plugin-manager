# Plugin Store Submission Checklist

**Last updated:** 2026-07-15 (aligned with [WoltLab Plugin Store guidelines](https://www.woltlab.com/pluginstore/en/guidelines/))  
**Version:** 1.1.1

WoltLab reviews submitted packages in **two stages** (official source):

1. **Automated** — on the real Plugin Store upload (syntax, archive, compatibility, …)
2. **Manual** — by staff (security, operability, UX, translations, …)

!!! quote "WoltLab Plugin Store guidelines (excerpt)"

    “The submissions are checked in **two steps** before they are released. A first **automatic check** works on purely formal grounds … The second step is a **manual review** by a WoltLab employee …”

    Full text: [Plugin Store guidelines](https://www.woltlab.com/pluginstore/en/guidelines/) — sections “Automated verification process” and “Manual review by a WoltLab employee”.

SWPM mirrors **stage 1 extensively on your machine** with `build` / `validate` — that is a **local pre-check**, not an upload. Stage 2 stays manual (functionality, UX, permissions).

**Required before a real store upload on woltlab.com:**

```bash
./tools/build.sh [PLUGIN_DIR]          # fails on template/build errors
./tools/validate-plugin.sh [PLUGIN_DIR]
```

Or in the main menu: **Option 4) Validate plugin** (or `./tools.sh validate`)

---

## 1. WoltLab pre-check (automatic on store upload)

What WoltLab checks on upload — and how you cover it **locally beforehand**:

| WoltLab criterion | Our tool / action |
|-------------------|-------------------|
| PHP and XML files syntactically correct | `validate-plugin.sh` → PHP/XML syntax |
| Archive contains all files declared in `package.xml` | `validate-plugin.sh` → file completeness |
| No junk files (`.DS_Store`, `Thumbs.db`, foreign PIP archives, …) | `validate-plugin.sh` + `build.sh` + `check-package-pip-archives.py` (only archives from `package.xml`; no demo `templates.tar` from a reused build slot) The build checks the staging directory and validation checks the finished archive. The PIP checker also flags `__MACOSX`, `._*` and `desktop.ini` in the package and its direct PIP archives. Remove the reported system files from the build input and rebuild. |
| Compatibility metadata complete and valid | `validate-plugin.sh` → `requiredpackages`, version |
| Minimum `com.woltlab.wcf` version with security support | `validate-plugin.sh` → min version (6.0+; use current 6.2.x at release) |

**Add-ons:** State clearly in the store listing that the **base app** is required. Product-line builds: [Product line](PRODUCT-LINE.md).

---

## 2. WoltLab manual review (staff)

WoltLab priority: **security first**, then operability and UX.

| WoltLab criterion | Our tool / manual check |
|-------------------|-------------------------|
| **Security:** bad parameters, SQL, missing permissions, XSS | `validate-plugin.sh`; manual admin/user flows, uploads |
| **Operability:** install through smoke test; UI aligned with WoltLab | ACP upload via `prepare-acp-install.sh`; plugin E2E / QA checklist |
| **API usage:** e.g. Guzzle/HTTPRequest instead of `file_get_contents`/`curl` | `validate-plugin.sh` → HTTP API check |
| **No test/debug code or baked-in test API keys** | `validate-plugin.sh` → debug code, test credentials |
| **Efficiency:** no obviously expensive DB queries | Manual: N+1, pagination; verify raw SQL against schema |
| **Translations:** DE **and** EN complete, equivalent content | `validate-plugin.sh` + optional `check-language-keys.py`; store listing DE/EN |
| **Copyright:** apps on app pages only; styles may show on all pages | Manual: no banners on foreign pages |
| **No implicit/explicit package server installation** | `validate-plugin.sh` → no `packageUpdateServer` PIP |

### Raw SQL / schema pitfalls (plugin reviews)

Before release, verify every **custom SQL query** against `install.sql` / DBObject — not every table has `isDisabled`; WCF 6.2 box limits live in `additionalData`, not `wcf*_box.limit`.

Typical mistakes:

- App table: use columns only if they exist in the schema
- `wcf*_box`: **no** SQL column `limit` — read from `unserialize(additionalData)['limit']`
- FormBuilder: fields with `hasSaveValue()===true` are written via `getData()` — JS-only `id` without a DB column causes UPDATE fatals; use `hasSaveValue()===false` for request-only hiddens (Core pattern: Captcha). Optional passwords: Suite `PasswordFormField`; empty on edit keeps the existing hash

---

## 3. Automatically checked criteria (`validate-plugin.sh` + `build.sh`)

- [ ] **PHP syntax:** all `.php` valid
- [ ] **XML syntax:** `package.xml` and PIP XMLs valid
- [ ] **File completeness:** declared files present
- [ ] **Translations:** `language/de.xml` **and** `language/en.xml`
- [ ] **Language XML structure:** item name matches category (`check-language-categories.py`)
- [ ] **Implicit PIP language keys:** keys from `option.xml` / `userGroupOption.xml` / `acpMenu.xml` present in `language/*.xml` (`check-language-pip-keys.py`, warning) — otherwise raw keys in ACP
- [ ] **DE address tone:** do not mix Sie and Du casually — or use the variant IF (`check-language-address.py`, warning)
- [ ] **Min version:** supported WCF version (security support)
- [ ] **No package servers:** no `packageUpdateServer` PIP
- [ ] **SQL injection:** no request data in SQL string concatenation
- [ ] **LIKE escaping:** `escapeLikeValue()` instead of `addcslashes()` (WCF 6.2.5+)
- [ ] **XSS:** no `|encodeHTML`/`|escape`; in `<script>` only `{unsafe:$var|encodeJS}` (`check-template-xss.py`, **build-breaking** in `build.sh`)
- [ ] **Debug code:** no `var_dump()`, `print_r()`, `console.log()` in release
- [ ] **Test credentials:** no hardcoded passwords
- [ ] **HTTP:** HTTPRequest/Guzzle instead of `file_get_contents`/`curl` for HTTP(S)
- [ ] **WoltLab Cloud:** no `exec()`, `shell_exec()`, `system()`, `passthru()`
- [ ] **Event listeners:** no dynamic properties on `$eventObj` (PHP 8.2+)
- [ ] **Archive:** no junk files in package

See also: [Security checks](SECURITY-CHECKS.md), [Template rules](WOLTLAB-TEMPLATE-RULES.md), [Language XML](LANGUAGE-XML.md)

---

## 4. AI-assisted tools (WoltLab policy, new 2026)

WoltLab allows AI **only as support**. The vendor must **independently** understand, maintain, and fix review feedback.

**For our development:**

- Always verify AI output against local sources (`woltlab-docs/`, `wcfsetup/`) and `validate-plugin.sh`
- Do not ship unverified SQL columns, template modifiers, or API assumptions from model answers
- Store upload only after human review + green validator

---

## 5. Store listing requirements

- [ ] **German description:** complete, factual
- [ ] **English description:** same content as German
- [ ] **Screenshots:** meaningful (**required for styles**; recommended for plugins)
- [ ] **Changelog / release notes:** documented
- [ ] **External links:** only at the end, only if relevant (demo, help)
- [ ] **No advertising** for offers outside the Plugin Store / no third-party shop promotion
- [ ] Links to **your own** add-on packages in the Plugin Store are allowed
- [ ] **License:** via store fields or external link → `text/plain`; valid TLS cert for HTTPS

Maintain store listing and screenshots in your **plugin repo** under `docs/store/`.

---

## 6. WoltLab Cloud (technical approval)

- [ ] Compatible with current WSC version
- [ ] Outbound HTTP(S) via Guzzle / proxy configuration
- [ ] No connections to non-standard TCP/UDP ports
- [ ] No bulk email sending
- [ ] No privileges reserved in managed hosting (e.g. direct DB administration)

---

## 7. Workflow: development → store

Same steps as the German checklist: build → validate → manual tests → upload → wait for review.

---

## 8. Common rejection reasons

### Critical (errors)

1. **Missing EN translation** → add `language/en.xml`
2. **SQL injection / wrong schema in raw SQL** → prepared statements; verify columns in `install.sql`
3. **XSS in templates** → plain `{$var}` (auto-escape); `{unsafe:…|encodeJS}` in scripts — **not** `|escape`/`|encodeHTML`
4. **Test credentials / debug code** → remove
5. **Package server** → remove `packageUpdateServer` PIP
6. **Missing permission checks** → explicit checks in form/page/action

### Important (warnings / notes)

1. **`file_get_contents()` for HTTP** → HTTPRequest/Guzzle
2. **Inefficient DB queries** → pagination, caching, avoid N+1
3. **Outdated min version** → current 6.2.x with security support
4. **Listing DE ≠ EN** → align texts

---

## Resources

- **Plugin Store guidelines:** https://www.woltlab.com/pluginstore/en/guidelines/
- **WoltLab Docs:** https://docs.woltlab.com/6.2/
- **Security (DB):** https://docs.woltlab.com/6.0/php/database-access/
- **Templates:** https://docs.woltlab.com/6.0/view/templates/
- **Security checks (this repo):** [SECURITY-CHECKS.en.md](SECURITY-CHECKS.md)

---

When WoltLab updates their guidelines, update this checklist and `validate-plugin.sh` — the WoltLab page above is the source of truth.
