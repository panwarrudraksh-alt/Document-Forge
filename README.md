# Document Forge

Document Forge is a Streamlit app for building resumes, CVs, cover letters, project proposals, and experience letters. Enter your profile in **Builder**, then choose a document from the sidebar. Drafts stay available as you navigate within the same session.

Use **Draft files** to download the current profile, skills, document text, and design choices as a JSON file. On a later visit, choose the file, review its contents, and select **Restore this draft**. Restoring replaces the document fields in the current session. The file contains personal information in plain text.

## Run locally

Use a Python virtual environment and run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

PDF generation works without an API key. To enable the AI assistant, set the `MISTRAL_API_KEY` environment variable or add the key to your local Streamlit secrets. When you request AI assistance, the app sends the relevant input to Mistral.

The job search uses RemoteOK or the built-in sample dataset. Sample results are labeled in the app. The match percentage counts the distinct listed skills that appear in your profile.

## Run the tests

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```
