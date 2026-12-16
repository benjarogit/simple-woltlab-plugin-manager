# Übergabe: SWPM – sichere Referenzen und Paketfamilien

## Updatevergleich / Update comparison (#25)

Der optionale Vergleich benötigt das Ausgangsarchiv und dessen erwartete SHA-256. Zwei gleich versionierte Ausgangspakete lösen nur bei abweichenden XML-Quellen einen Befund aus. Der vollständige Werkzeuglauf bestand mit 138 Python-Tests und den Shell-Prüfungen. Den Zielstand anschließend mit Bestandsdaten testen.

Use the documented baseline flags in `tools/README.md`. The comparison covers option and object type sources. Review script migrations and removed files manually. The regression includes different payloads sharing the same version.

## Systemdateien im Paket / Package metadata (#23)

Der PIP-Prüfer meldet Systemdateien im Paket und in den direkt enthaltenen PIP-Archiven. Zehn vorher übersehene Fälle schlagen jetzt wie erwartet fehl. Vier zulässige Vergleichsfälle bleiben erfolgreich. Der Prüfblock aus dem Build bricht bei einer Testdatei in files.tar ab und akzeptiert das saubere Archiv.

Run the regression with `python3 -B tools/tests/test_check_package_pip_archives.py`. It covers both staging and finished archives, custom file names, compressed styles, unreadable payloads and demo templates. The build check was exercised in isolation. No release was produced.

## Missing translations / Fehlende Übersetzungen (#21)

The validator skips the informational list of unused phrases when reporting missing translations. The regression with 12,000 unused phrases previously stopped with status 141. Both language sections and the source locations now reach the output. The validation still counts the error and removes its temporary file.

Bei fehlenden Übersetzungen lässt die Validierung die Liste ungenutzter Sprachvariablen in der Fehlerausgabe aus. Die Regression mit 12.000 ungenutzten Sprachvariablen brach zuvor mit Status 141 ab. Jetzt erscheinen beide Sprachabschnitte und die Fundstellen. Die Prüfung zählt den Fehler weiterhin und entfernt ihre temporäre Datei.

## Numeric template IDs / Numerische IDs in Templates (#19)

The template modifier check flags localized numbers in data-object-id and data-link-id. Use an integer such as `{@$id|intval}` for numeric IDs. Keep `{#$count}` for displayed counts. This check covers direct numeric output in HTML attributes. It does not evaluate generated JavaScript or resolve variables.

Die Prüfung der Template-Modifier meldet lokalisierte Zahlen in data-object-id und data-link-id. Für numerische IDs eignet sich eine ganze Zahl wie `{@$id|intval}`. Sichtbare Anzahlen dürfen weiterhin `{#$count}` verwenden. Die Prüfung erfasst direkte numerische Ausgaben in HTML-Attributen. Sie wertet weder generiertes JavaScript aus noch löst sie Variablen auf.

## ACP-Assetprüfung für gestufte Familienquellen eingegrenzt und bestätigt

Der isolierte Familien-Build mit `81d605b` brach ab, weil die ACP-Assetprüfung bei Familienpfaden `package.xml` im äußeren Buildverzeichnis suchte. Die Korrektur nutzt ein vorhandenes `temp_edit/package.xml` und überspringt den aufgelösten Eintrag des gerade gebauten Pakets. Assets aus Familiennachbarn werden weiterhin nur über deklarierte Pflichtabhängigkeiten berücksichtigt.

Fünf ACP-Assettests des isolierten Kandidaten bestanden. Der neue Fall prüft den gestuften Pfad des Prüfpakets und seiner Pflichtabhängigkeit sowie eine fehlende Datei. Anschließend bestanden derselbe Familien-Build und die strikte SWPM-Validierung ohne Befunde. Der private Nachweis `goal-family-current-committed-payload-20261211.json` hat die SHA-256 `f714fb33e3f72cb940c2493198940f62e4088f24cd6497d7c049289797d782f2`. Unabhängig davon bleiben die weiteren lokalen Änderungen an AMD- und Build-Prüfungen im Arbeitsbaum. GitHub-CI und Review des neuen Commits sind getrennte Nachweise. [SWPM PR #6](https://github.com/benjarogit/simple-woltlab-plugin-manager/pull/6)

## TypeScript-Referenz der WoltLab-6.3-Linie aktualisiert

Die bestehende Synchronisierung für 6.3 aktualisierte WoltLabs `d.ts` von `8e95179` auf `763235f`. Der vorige Commit bleibt über eine lokale Git-Referenz erreichbar. Die vorherige Lockdatei wurde bytegleich im Referenzverlauf gesichert. Der anschließende lesende Abgleich bestätigte alle sechs Git-Referenzen der Linie 6.3. Für 6.2 waren bereits alle sechs Git-Referenzen aktuell. Die 6.2-Lockdatei behielt ihre Prüfsumme. Installierte Suites und Core-ZIPs waren außerhalb des Abgleichs.

Die 42 Tests zur Referenzauswahl und Synchronisierung bestanden. Lokale Nachweise liegen im gemeinsamen Workspace unter `development-harness/.state/live/swpm-d-ts-refresh-run1/`. [Offizielle TypeScript-Referenz](https://github.com/WoltLab/d.ts/commit/763235f8c384652c91095d706aebd99039f6e06f)

## Strict prüft AMD-Exporte aus erforderlichen Familienpaketen

Der AMD-Prüfer folgt dem expliziten Familienmanifest über direkte und transitive Pflichtabhängigkeiten. Deren Module werden nur über einen Installations-Datei-PIP mit Ziel WCF berücksichtigt. Optionale Geschwister können fehlende Module nicht ersetzen. Bei explizitem `files_wcf/` wird eine dadurch verdrängte Root-Datei nicht als Anbieter erkannt. Der Validator führt den Prüfer auch ohne Sprachverzeichnis aus und wertet Fehler auf stderr sowie einen stillen Fehlercode aus.

Die Werkzeugtestsuite bestand mit 119 Tests aus dem selektiven Git-Index. Darunter sind 32 Fälle für AMD-Auflösung, Exportform und Validator-Aufruf. Bash-Syntax war gültig. ShellCheck meldete dieselben Befunde vor und nach der Änderung. Die beiden privaten Updatearchive bestanden Build und Strict ohne Warnungen. Ihre 31 und 58 Nutzdateien waren bytegleich zu den zuvor gebauten Archiven. Die eigentliche Paketaktualisierung im ACP bleibt separat. Belege liegen unter `development-harness/.state/live/swpm-required-amd-run3/`. [Issue #8](https://github.com/benjarogit/simple-woltlab-plugin-manager/issues/8)

## Gemischtes WCF-Dateilayout schlägt vor dem Packen fehl

Die gemeinsame PIP-Quellprüfung von Build und Validator meldet jetzt Root-Dateien in `js/`, `lib/bootstrap/` und `acp/uninstall/`, wenn `files_wcf/` das Packlayout vorgibt. Das bisher unterstützte Root-Layout und das explizite Layout bleiben verfügbar. Der Fehler nennt die ausgelassenen Verzeichnisse. Im JSON-Bericht stehen sie unter `shadowed_wcf_sources`.

Vier Regressionstests und die vollständige Werkzeugtestsuite waren erfolgreich. Zwei neutrale Pakete enthielten im tatsächlichen `files_wcf.tar` beide erwarteten Dateien bytegleich. Build und Validator wiesen das gemischte Layout ab. Der fehlgeschlagene Build erzeugte kein Paket. Die Prüfung deckt Quelllayout und Archivinhalt ab. Eine native Installation war für diese Werkzeugprüfung außerhalb des Umfangs. [Issue #7](https://github.com/benjarogit/simple-woltlab-plugin-manager/issues/7)

## WoltLab-Referenzen vom 3. Dezember 2026

Die bestehende Synchronisierung für 6.3 aktualisierte WCF von `d41bb58` auf `2a278cf`. Sie archivierte den bisherigen Lock bytegleich. Die nachgelagerte Prüfung meldete alle sechs Referenzen als aktuell. Der 6.2-Lock behielt seine Prüfsumme. Die Testinstallationen wurden dabei nicht verändert.

Lokaler Nachweis im privaten Prüfprotokoll zu Lauf 3.

## Sprachschlüssel aus erforderlichen Paketen

Die explizite Sprachprüfung erkennt literale Sprachschlüssel aus WoltLabs `FormFieldValidationError`, auch in mehrzeiligen Aufrufen. Sind die Paketquellen in einem expliziten Familienmanifest beschrieben, lesen die explizite und die PIP-Sprachprüfung auch die im Installations-PIP registrierten Sprachdateien der erforderlichen Pakete. Die Prüfung folgt dabei nur Pflichtabhängigkeiten und hält deutsche und englische Übersetzungen getrennt. Optionale Pakete liefern keine garantierten Sprachschlüssel.

Die Tests decken unter anderem fehlende englische Übersetzungen, optionale Geschwister, transitive Anforderungen und nicht deklarierte Sprachdateien ab. Einzelpakete können weiterhin ohne Familienmanifest geprüft werden.

## Offizielle Git-Referenzen der Linie 6.3 aktualisiert

Der vorhandene SWPM-Abgleich aktualisierte den WCF-Git-Checkout von `d7079cb64b56512154a8b3daa7ad47c357b77d41` auf `d41bb58ec076c804cfa8f8f551bf271ca72e5cd6`. Die vorherige Lockdatei ist bytegleich im Referenzverlauf gespeichert. Der alte Commit ist als Vorfahr und über eine eigene lokale Git-Referenz erreichbar. Die fünf übrigen Pins und die 6.2-Lockdatei blieben unverändert.

Der lesende Nachvergleich bestätigte alle sechs Pins. Die vorhandenen 42 Tests zu Referenzauswahl und Synchronisierung bestanden. Der Abgleich betrifft Entwicklung und Paketvalidierung mit Git-Referenzen. Die installierten Test-Suites und Core-ZIPs behalten ihren jeweiligen Stand. Belege liegen im privaten Prüfprotokoll zu Lauf 2. [Offizieller WoltLab-Commit](https://github.com/WoltLab/WCF/commit/d41bb58ec076c804cfa8f8f551bf271ca72e5cd6)


## Offizielle WoltLab-6.3-Referenz aktualisiert – 2. Dezember 2026

Der explizite SWPM-Referenzabgleich aktualisierte den WCF-Git-Checkout unter `.references/6.3/` von `a50fea7c90e8536f7d11da5806e3a524e0adce3a` auf `d7079cb64b56512154a8b3daa7ad47c357b77d41`. Der Ausgangscommit ist als lokale Git-Referenz gesichert. Die vorherige 6.3-Lockdatei liegt bytegleich im Referenzverlauf. Die übrigen fünf Referenzen waren aktuell. Die 6.2-Lockdatei war vor und nach dem Abgleich bytegleich.

Der anschließende lesende Abgleich bestätigte alle sechs Pins. Die vorhandenen 42 Tests zu Referenzauswahl und Synchronisierung bestanden. Dieser Abgleich betrifft Git-Referenzquellen für SWPM. Installierte Suites und Suite-Archive waren außerhalb des Laufs. Private Nachweise liegen im privaten Prüfprotokoll zu Lauf 1. [Offizieller WoltLab-Commit](https://github.com/WoltLab/WCF/commit/d7079cb64b56512154a8b3daa7ad47c357b77d41)

## Offizielle WoltLab-6.3-Git-Referenz aktualisiert – 30. November 2026

Der lesende Abgleich meldete ausschließlich den WCF-Git-Checkout der expliziten Linie 6.3 als veraltet. Der vorhandene SWPM-Abgleich synchronisierte ihn von `35378dd8…` auf `b84bbc32…`. Der Ausgangscommit ist als lokale Git-Referenz bewahrt und die vorherige Lockdatei ist gesichert. Die fünf anderen Git-Referenzen bestehen den Abgleich weiterhin. Der Schritt betraf die Git-Referenzen für die Entwicklung.

## Getrennte Referenzlinien und eigenständiges Recovery – 22. November 2026

SWPM bleibt allgemeines Werkzeug für Einzelplugins, Apps und beliebige Paketfamilien. Die Zielversion wird ausdrücklich aus Paket-/WCF-Kompatibilität und gegebenenfalls ausgewähltem Familienmanifest bestimmt. Keine stillschweigende neueste Linie, kein Rückgriff auf fremde Core-/Typdefinitionen. Referenzen liegen getrennt unter `.references/X.Y/`; explizite alte Roots bleiben auswählbar. Herkunft, Branch, Commit und Core-Archivhash werden protokolliert. JSON-tsconfig mit direkten Compilerpfaden erforderlich; geerbte Konfigurationen werden mit Fehler abgewiesen. Verwaltete Referenzen erfordern eigenständige Git-Checkouts ohne umgeleitete oder geteilte Metadaten.

Unabhängig reproduzierte Grenzfehler wurden gezielt korrigiert: Referenzpfad-Vorfahren, native TypeScript-Wildcard-Aliase, umgeleitete Git-Arbeitsverzeichnisse/Metadaten und die vom Updater abweichende Statusanzeige. Tatsächliche finale lokale Prüfungen: **171 Python-Tests und sieben Shellprüfungen** am vollständigen vorhandenen Arbeitsbaum. Davon getrennt: **61 Python-Tests und sieben Shellprüfungen** am selektiven Commit-Kandidaten. Frühere PIP-/AMD-/Familienänderungen wurden nicht pauschal in diesen Kandidaten aufgenommen. Keine Behauptung eines vollständigen Shellcheck-, PHPStan-, Windows-, Store- oder Live-PASS.

Die sechs offiziellen 6.3-Git-Referenzen wurden separat synchronisiert. Vorhandene aktive Git-Referenzen, Lockdatei und Core6.2.6-Download blieben unverändert; alte Provenienz vorher gesichert. Kein neuer stabiler Core-ZIP-Download und keine Änderung an Benjaros installiertem Oktober-Core. Portable Provenienz: `docs/REFERENCE-UPDATE-20261122.json`; Anleitung und Grenzen: `tools/docs/VERSIONED-REFERENCES.de.md` und `.en.md`.

Das eigene Recovery gehört vollständig ins eigenständige Repository `sc-woltlab-plugin-recovery`. Ursprüngliche öffentliche Historie und relevante SWPM-Quellenhistorie erhalten; 53 Ausgangsdateien hashgenau importiert. Geprüfter Entwicklungscommit `6488cc7` normal gepusht, Draft-PR1 im Recovery-Repository. Eigenständige13 Offline-Regressionen, Syntax, Build und rein planender Publisher geprüft; kein automatischer Commit/Tag/Push/Release. Die alte SWPM-Kopie erst nach Quellen-/Historienvergleich und eigenständiger Prüfung reversibel archiviert. WSC Lokals offizielles Recovery bleibt separat; keine Live-Reparatur vorgenommen.

Entwicklungsbranch `codex/versioned-workspace-20261122`. Quellen, selektiver Index, vollständiger lokaler Arbeitsbaum, GitHub-CI und externe Reviews bleiben getrennte Nachweise. Übrige ältere uncommittierte Manager-Arbeiten erhalten und privat gesichert; nicht als fertig mitveröffentlicht. Kein Merge in main, kein Force-Push und kein Release. Nächster Schritt: allgemeine noch uncommittierte Prüfwerkzeuge einzeln auf Abhängigkeiten und Publikationsreife prüfen; SHR1NKR-spezifische Logik bleibt ausschließlich im Familienrepository.

Die folgenden Einträge sind historische Zwischenstände.

Stand: 13. November 2026. Manager bleibt generisch; die aktuelle Zielerweiterung betrifft WoltLab 6.3 als Entwicklungsstand, keine pauschale Release-Freigabe.

## Änderungen dieser Runde

- `sync-woltlab-git.py`: explizite Branches, lesender Status ohne Git-Fetch/Checkout/Cache-Dateien, Schutz schmutziger Quellen und lokaler Commits, keine Hard-Resets oder Löschung fremder Verzeichnisse, Fehlerstatus bei fehlenden Branches/Teilfehlern, Commit-Protokoll. Acht lokale Git-Fixture-Regressionstests.
- `update-woltlab-version.sh`: expliziter `--check` bleibt lesend, Git-Referenzen und stabile Core-ZIPs getrennt. `--refs-only 6.3` setzt keinen offiziellen 6.3-Download voraus. `sync-woltlab-references.sh` nutzt die konfigurierte Linie statt fest 6.2.
- Validator löst die Mindestversion von `com.woltlab.wcf` XML-basiert auf, unabhängig von Reihenfolge/Anführungszeichen der Abhängigkeiten. 6.3 wird erkannt, aber nicht als automatisch releasefähig bewertet.
- TypeScript-Build erhält das tatsächlich gewählte Plugin explizit; kein zufälliger erster Build-Slot. Regressionstest mit zwei Paketen.
- ACP-Assetprüfung berücksichtigt von WCF gelieferte Dateien über `WOLTLAB_CORE_REFERENCE`/`WOLTLAB_ROOT` sowie ausdrücklich erforderliche Familienpakete über `SWPM_FAMILY_MANIFEST`. Optionale Siblings gelten nicht als garantierte Ressourcen. Familien-Pipeline reicht Manifest weiter.
- Page-Options-Prüfung betrachtet nur den tatsächlichen `checkModules`-Methodenrumpf, auch bei Rückgabetyp und verschachtelten Klammern. Darstellungs-/Timing-Konstanten anderer Methoden sind keine Zugriffssperren.
- Fehlerhaftes console.log-grep und unnötige `com.`-Beschränkung bei Paketnamen korrigiert. Generischer CLI-Installationshelfer unterstützt expliziten Host und moderne authentifizierte WCF-Sessioncookies; keine Zugangsdaten im Quellcode.

## Referenzstand und lokale Arbeit

Sechs offizielle Referenzprojekte stehen lokal auf 6.3-Commits. Ursprüngliche 6.2-Bäume samt lokaler Änderungen sind unter `.references/6.2-preserved/` erhalten. Aktive SHAs stehen lokal in `reference-lock.json`; `tools/.env` wählt lokal Linie 6.3. Beides sind lokale Arbeitsdaten, keine Veröffentlichung von WoltLab-Quellen.

Vorhandene fremde Änderungen bleiben erhalten. Insbesondere Audit-/Installationsreste, produktspezifische Einmalhelfer sowie weitere ungesichtete Prüfer/Dokumentänderungen nicht pauschal in diesen Commit aufnehmen. Tests und Registry nur für die hier bearbeiteten generischen Prüfungen aufnehmen; andere lokale Erweiterungen getrennt halten.

## Prüfungen

Lokaler Testeinstieg: `bash tools/tests/run-tests.sh`. Neue/angepasste Testfälle umfassen sicheren Git-Sync, XML-Abhängigkeitsauflösung, explizite TS-Auswahl, WCF-/Pflichtabhängigkeits-Assets und präzise Options-Gates. Python-Tests, Bash-Syntax und Shellcheck der neuen Sync-/Wrapperpfade erfolgreich. Gesamte Produktfamilie konnte über die bearbeitete Pipeline gebaut werden. Das ist keine vollständige API-/Browser-/Store-Abnahme.

Bekannte Grenze: Validator durchsucht noch Entwicklungsbäume/node_modules und erzeugt dadurch irreführende Debug-/Cloud-Warnungen. Quell- und ausgelieferten Paketumfang künftig klarer trennen. Syntaxprüfung erkennt keine PHP-8.5-Laufzeit-Deprecations; passende Browser-/Laufzeittests bleiben erforderlich.

Der Recovery-Werkzeugbereich behält sein eigenes `dev/HANDOFF.md`; weder neue Recovery-Veröffentlichung noch destruktive Recovery-Tests dieser Runde.
