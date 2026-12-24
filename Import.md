# Importing recipes (JSON)

ForkStack imports recipes from a JSON file. Converting a PDF or Word cookbook into that JSON is done **outside** ForkStack with an AI assistant (e.g. Claude), so ForkStack has no AI dependency or API key. Only text-based documents are supported (no OCR of scans). Images are not imported.

## Flow
1. **Import** (top bar) → upload the `.json` file (max 2000 recipes and 10 MB per file; split large books, e.g. one file per chapter).
2. The file is validated. Any error names the recipe number; nothing is created.
3. **Preview:** recipes are grouped by their suggested `path`. For each group choose the destination:
   - an **existing node** from your own cookbooks (blank = top level), and/or
   - a **new path** (`Desserts / Cakes`) created below it. Names that already exist (case-insensitive) are reused, missing ones are created.
   - Untick recipes to skip them; titles can be edited.
4. **Duplicates:** a title that already exists in the destination node, or repeats in the file, is warned about. Choose globally to **auto-rename** (`Title (2)`, `Title (3)`…) or **skip**. Duplicates are re-checked against the final destination on confirm, so the warning in the preview is a hint only.
5. **Confirm:** everything is created in one transaction (all or nothing). Imported recipes are owned by you and private.

Uploaded files are kept in the server's temp directory (`/tmp/forkstack-import`) for up to 2 hours between preview and confirm, and deleted after a successful import.

## File format
```json
{
  "format": "forkstack-import",
  "version": 1,
  "recipes": [
    {
      "title": "Chocolate Cake",
      "path": ["Desserts", "Cakes"],
      "sections": [
        {"group": "Cake",  "ingredients": "200g flour\n...", "method": "Mix...\nBake..."},
        {"group": "Sauce", "ingredients": "...",            "method": "..."}
      ]
    }
  ]
}
```
- `title` required, max 200 chars. `path` optional: a list of names or `"A / B"` (max 10 levels); it is only a suggestion.
- `sections` required (max 20): `group` (optional heading), `ingredients`, `method`. Each may be a string or a list of lines. Fully empty sections are dropped.
- `format`/`version` are optional; a bare list of recipes is also accepted.

## Prompts for the AI
The **Import** page walks the user through it with copy buttons: **Prompt A** (first message with the PDF: explains the format and rules, then waits), **Prompt B** (convert one named chapter, repeated per chapter) and **Prompt C** (continue if the answer was cut off), plus the format description, a full example and tips. The prompts live in `app/templates/import_upload.html`; keep them in step with the format above.

## Implementation
`app/importing.py` (validation, destination resolution, creation), `app/blueprints/importer.py` (routes `/import`, `/import/confirm`), templates `import_*.html`. Large previews need `MAX_FORM_PARTS` / `MAX_CONTENT_LENGTH` raised in `config.py`.
