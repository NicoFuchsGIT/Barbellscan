# Manuskript (Entwurf)

| Datei | Inhalt |
|---|---|
| `Barbellscan_manuscript_draft.docx` | Entwurf der Arbeit in der FH-Vorlage (Englisch, Kurzfassung Deutsch) |
| `Barbellscan_manuscript_draft.pdf` | Vorschau, mit LibreOffice gerendert |
| `manuscript.txt` | Text der Kapitel 1–5 (Quelle für den Build) |
| `build_paper.py` | Baut die DOCX aus Vorlage, Text, `data/derived` und `data/plots` |
| `beam_check.py` | Explorativer Balkenmodell-Vergleich für ΔD_ring (Diskussion, Table 4) |
| `make_schematic.py` | Abbildung 1 (Messaufbau, Schema) |
| `template.docx` | FH-Vorlage (Bachelorarbeit, barrierefrei, 13.01.2026) |

Neu bauen (nach `deflect`/`stats`/`plot`):
```
uv run python paper/beam_check.py
uv run python paper/make_schematic.py
uv run --with python-docx python paper/build_paper.py <pfad/zu/soffice.py>
```
Der Build rendert die Datei zweimal mit LibreOffice, um die Seitenzahlen in Inhaltsverzeichnis und Abbildungs-/Tabellenverzeichnis einzutragen. Word aktualisiert beim Öffnen alle Felder (Inhaltsverzeichnis, Verweise).

Gelb markierte Stellen im Dokument sind offen (Personenkennzeichen, Datum, LV-Name, Messtage, Monolift-Modell, Kamera-Firmware, Stativ, Klebeband, Begründung der Gelbschwelle, Repository-Link, Unsicherheitsbudget, KI-Dokumentation).
