# User Research Automation Agent

This agent automates the process of generating interview summaries from transcripts using Google Gemini and Google Drive.

## Features
- **Automated Summaries**: Reads transcripts from a Google Drive folder and generates structured summaries.
- **Template Based**: Uses a specific Google Doc template to format the output.
- **Version Control**: Checks the "IV Version" in your Interview Guide and ensures all summaries match the current version. If the guide is updated, old summaries are automatically regenerated.
- **Manual Trigger**: Run the script whenever you want to process new files.

## Setup

### 1. Google Cloud Setup
1.  Go to the [Google Cloud Console](https://console.cloud.google.com/).
2.  Create a new project.
3.  Enable the **Google Drive API**.
4.  Create **OAuth 2.0 Client IDs** (Desktop App).
5.  Download the `credentials.json` file and place it in this folder.

### 2. Google Drive Setup
1.  Create a folder for **Transcripts**.
2.  Create a folder for **Meeting Notes**.
3.  Inside **Meeting Notes**, create:
    *   Your Interview Guide document (e.g., named "Interview Guide"). **Must contain a line like "Version: 1.0"**.
    *   Your Template document (e.g., named "Interview Summary Template").
4.  Get the **Folder IDs** for both folders (from the URL).

### 3. Configuration
1.  Open `agent.py`.
2.  Update `TRANSCRIPTS_FOLDER_ID` and `MEETING_NOTES_FOLDER_ID` with your IDs.
3.  Update `IV_GUIDE_FILENAME` and `TEMPLATE_FILENAME` if you named your files differently.

### 4. API Key
1.  Get a Gemini API Key from [Google AI Studio](https://aistudio.google.com/).
2.  Rename `.env.example` to `.env`.
3.  Paste your key into `.env`.

## Usage
1.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
2.  Run the agent:
    ```bash
    python agent.py
    ```
3.  Follow the authentication prompt in your browser.

## File Naming Convention
- **Transcripts**: `Call X - Interview Transcript [Name] ([Company])`
- **Summaries**: `Call X - Interview Summary [Name] ([Company])`
