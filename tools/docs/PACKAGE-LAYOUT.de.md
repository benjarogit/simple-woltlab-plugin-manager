# Paket-Quellenlayout (SWPM)

Kurz: In welchen Ordnern liegen die Dateien, und was landet im fertigen `.tar.gz`?

SWPM packt aus `temp_edit/` (oder dem Plugin-Root — die **Arbeitskopie** mit `package.xml`). Build, TypeScript und Validate gehören zum normalen Ablauf dazu.

**PIP** = Package Installation Plugin: Installationsschritte in `package.xml` (Dateien, Templates, Optionen, …). Template-Details: [Template-Regeln](WOLTLAB-TEMPLATE-RULES.md). Mehrere Pakete: [Produktlinie](PRODUCT-LINE.md).

## Fertiges Paket (Release-Ablage)

Nach `./tools/build.sh` liegt das installierbare Archiv **zentral** unter dem SWPM-Workspace:

```text
releases/
├── basis-plugin/
│   └── com.vendor.myapp_v1.2.3.tar.gz
└── mein-plugin-b/
    └── com.vendor.other_v0.1.0.tar.gz
```

Der Unterordner heißt wie dein Plugin-Ordner (nicht die Paket-ID). `unpack`, `prepare-acp-install` und `gitpush` suchen dort zuerst; alte `.tar.gz` direkt im Plugin-Root werden noch als Fallback gefunden. Pro Plugin behält der Build die letzten fünf Versionen.

**Wichtig — ein Ordner = ein Produkt:** Derselbe Ordner für zwei Plugins kann alte Build-Dateien vermischen. SWPM speichert die zuletzt gebaute Paket-ID (`.swpm-slot-package-id`) und **stoppt** bei einem Wechsel — mit klarer Meldung, was du tun kannst. Einmalig erzwingen: `SWPM_ALLOW_SLOT_SWITCH=1 ./tools/build.sh …` (wischt dann alte Artefakte). Zusätzlich: nur Archive aus der aktuellen `package.xml` kommen ins Paket.

## Layout-Ordner

| Ordner | Erzeugt | Bedeutung |
|--------|---------|-----------|
| `templates/` | `templates.tar` | **Standardort** — Frontend-Templates (`.tpl`) hier ablegen |
| `acptemplates/` | `acptemplates.tar` | Templates für das Admin Control Panel (ACP) |
| `files/` | `files.tar` | Inhalt von `files/` statt `lib/`, `acp/`, `style/` im Root |
| `files_wcf/` | `files_wcf.tar` | Dateien für das WCF-Verzeichnis statt `js/`, `lib/bootstrap/` und `acp/uninstall/` im Root |
| `style/style.xml` | `style.tar` / `style.tgz` / `style.tar.gz` | Style-PIP — Archivname kommt aus `package.xml` (`pack-style-tar.sh`) |

Wenn `files_wcf/` vorhanden ist, packt SWPM die WCF-Dateien aus diesem Ordner. Build und Validierung melden einen Fehler, wenn gleichzeitig WCF-Dateien unter `js/`, `lib/bootstrap/` oder `acp/uninstall/` im Root liegen. Verwende für alle WCF-Dateien dasselbe Layout. Der integrierte TypeScript-Build verwendet das Root-Layout mit Ausgabe nach `js/`. Bereits kompilierte Module können im expliziten Layout unter `files_wcf/js/` liegen.

### Style-Pakete (reiner Stil, z. B. Theme)

Quellen unter `style/`:

| Datei / Ordner | Rolle |
|----------------|--------|
| `style/style.xml` | Metadaten, Referenzen auf Variablen/Bilder/Templates |
| `style/variables.xml` | Style-Variablen (WoltLab erzeugt daraus CSS) |
| `style/variables_dark.xml` | optional Dark Mode |
| `style/images/` | wird zu `images.tar` |
| `style/templates/` | wird zu `templates.tar` |
| Preview-/Cover-Bilder | wie in `<image>` / `<coverPhoto>` benannt |

In `package.xml` z. B. `<instruction type="style">style.tgz</instruction>` — SWPM packt dann **genau diesen** Dateinamen.

**scssphp:** Brauchst du in SWPM nicht. WoltLab erzeugt CSS aus den Variablen selbst. Eigene `.scss` in `style/` werden nicht kompiliert (höchstens Warnung). App-Plugins mit fertigem CSS: `style/` + `check-style-assets.py`.

**Frontend-Templates:** Die Quelle ist `templates/*.tpl`. Liegen `.tpl`-Dateien noch im Root, packt SWPM sie weiter (Legacy-Fallback) und warnt. Existieren **beide** Layouts gleichzeitig, bricht der Build ab — bitte Root-Dateien nach `templates/` verschieben. Mit `build.sh --strict-layout` bzw. `validate-plugin.sh --strict` sind auch reine Root-`*.tpl` ein Fehler. Beim Entpacken landet `templates.tar` in `templates/` — nicht als lose Dateien im Root. PIP-XMLs (`option.xml`, `page.xml`, …) bleiben im Paket-Root.

Wenn `files/` existiert, wird **nur** daraus gepackt (nicht zusätzlich `lib/`). Nutze entweder das klassische Layout (`lib/`, `acp/`, `style/`) oder das `files/`-Layout — nicht beides gemischt.

**Keine leeren Ordner unter Pack-Wurzeln:** `tar` nimmt auch Verzeichnisse ohne Dateien mit (z. B. leeres `files/acp/` → `./acp/` im Archiv). ACP-PHP gehört typisch nach `files/lib/acp/…`; ein leeres `files/acp/` ist oft ein Scaffold-Rest. Checker: `check-empty-pack-dirs.py` (Build bricht ab).

## CLI-Flags

```bash
./tools/build.sh --json patch          # JSON-Report auf stdout (CI)
./tools/build.sh --strict-layout same  # Root-*.tpl → Fehler
./tools/check-pip-sources.py --json    # PIP-Check als JSON
./tools/check-pip-sources.py --strict-case  # Pfad-Groß/Kleinschreibung wie auf dem Server
./tools/check-template-layout.py [--strict] temp_edit
./tools/validate-plugin.sh --strict [plugin]
```

Für die Include-Prüfung muss `WOLTLAB_CORE_REFERENCE` (ersatzweise `WOLTLAB_ROOT`) auf das zur Zielversion passende Core-Verzeichnis mit `templates/header.tpl` bzw. `acp/templates/header.tpl` zeigen. Der Prüfer untersucht statische Includes in den Quellverzeichnissen `templates/` und `acptemplates/`. Er übernimmt die Anwendung der Installationsanweisung oder bei Apps das letzte Segment des Paketnamens.

Liegt etwa `exampleAdd.tpl` nur in der Anwendung `example`, benötigt `{include file='exampleAdd' application='example'}` die explizite Zuordnung. Ohne sie sucht der Compiler in `wcf`. Der Prüfer warnt bei fehlender Zuordnung. Mit `--strict` beendet er sich dann mit Code 2. Dynamische Namen und explizite Verweise auf andere Anwendungen bleiben ungeprüft. Fehlende Referenzen oder mehrdeutige Archive erscheinen als Hinweis und in `include_skipped` im JSON-Bericht. Die native Kompilierung bleibt erforderlich.

`--json` bei `build.sh` unterdrückt die normalen Logzeilen nicht; der JSON-Block erscheint am Ende bei Erfolg (`ok: true`) oder bei `build_fail` auf stderr (`ok: false`).

## Weitere SWPM-Funktionen

- `validate-plugin.sh` (Store, XSS, Sprachen)
- Git-Push / Release
- TypeScript-Kompilierung
- Docker-Helfer für die lokale ACP-Installation (optional)
