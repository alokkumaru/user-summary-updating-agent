import os
import re
import io
import time
import logging
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload
import google.generativeai as genai
from dotenv import load_dotenv

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Configuration
SCOPES = ['https://www.googleapis.com/auth/drive']
# TODO: Replace these with your actual Google Drive Folder IDs
TRANSCRIPTS_FOLDER_ID = 'YOUR_TRANSCRIPTS_FOLDER_ID_HERE'
MEETING_NOTES_FOLDER_ID = 'YOUR_MEETING_NOTES_FOLDER_ID_HERE'

# Filenames to look for
IV_GUIDE_FILENAME = 'Interview Guide' # Rename your guide file to this or update this line
TEMPLATE_FILENAME = 'Interview Summary Template' # Rename your template file to this or update this line

# Gemini Setup
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    logger.error("GEMINI_API_KEY not found in .env file!")
else:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.0-flash')

def authenticate_drive():
    """Authenticates with Google Drive API."""
    logger.info("Authenticating with Google Drive...")
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            logger.info("Refreshing expired credentials...")
            creds.refresh(Request())
        else:
            logger.info("No valid credentials found. Initiating login flow...")
            flow = InstalledAppFlow.from_client_secrets_file(
                'credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    logger.info("Authentication successful.")
    return build('drive', 'v3', credentials=creds)

def get_file_content(service, file_id, mime_type):
    """Downloads file content. Exports Google Docs to plain text."""
    try:
        if 'application/vnd.google-apps.document' in mime_type:
            request = service.files().export_media(fileId=file_id, mimeType='text/plain')
        else:
            request = service.files().get_media(fileId=file_id)
        
        file = io.BytesIO()
        downloader = request.execute()
        return downloader.decode('utf-8')
    except Exception as e:
        try:
            if 'application/vnd.google-apps.document' in mime_type:
                 response = service.files().export(fileId=file_id, mimeType='text/plain').execute()
                 return response.decode('utf-8')
        except:
            pass
        logger.error(f"Error reading file {file_id}: {e}")
        return ""

def list_files(service, folder_id):
    """Lists all files in a specific folder."""
    logger.info(f"Listing files in folder ID: {folder_id}")
    results = []
    page_token = None
    while True:
        response = service.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            fields="nextPageToken, files(id, name, mimeType)",
            pageToken=page_token
        ).execute()
        results.extend(response.get('files', []))
        page_token = response.get('nextPageToken')
        if not page_token:
            break
    logger.info(f"Found {len(results)} files.")
    return results

def extract_version(text):
    """Extracts version string like 'Version: 1.2' or 'IV Version: 1.0'."""
    match = re.search(r'(?:IV\s*)?Version[:\s]+([\d\.]+)', text, re.IGNORECASE)
    if match:
        return match.group(1)
    return None

def parse_transcript_filename(filename):
    """Parses 'Call X - Interview Transcript [Name] ([Company])'."""
    # Regex to capture Call Number (X) and the rest of the identifier info
    # Adjust this regex if your naming convention is different
    match = re.match(r'Call\s+(\d+)\s*-\s*Interview Transcript\s+(.*)', filename, re.IGNORECASE)
    if match:
        return {
            'call_number': match.group(1),
            'identifier': match.group(2).strip()
        }
    return None

def parse_summary_filename(filename):
    """Parses 'Call X - Interview Summary [Name] ([Company])'."""
    match = re.match(r'Call\s+(\d+)\s*-\s*Interview Summary\s+(.*)', filename, re.IGNORECASE)
    if match:
        return {
            'call_number': match.group(1),
            'identifier': match.group(2).strip()
        }
    return None

def generate_summary(transcript_text, iv_guide_text, template_text, iv_version):
    """Generates the interview summary using Gemini."""
    logger.info("Sending request to Gemini...")
    prompt = f"""
    You are a helpful assistant who is supposed to analyze the entire transcript file submitted by user and derive the relevant insights to answer the question in the IV. 
    Each question's response should cover all the relevant insight from the transcript.
    
    **IV Guide (Version {iv_version}):**
    {iv_guide_text}
    
    **Template Structure:**
    {template_text}
    
    **Transcript:**
    {transcript_text}
    
    **Instructions:**
    1. The output document should follow the template provided above.
    2. **CRITICAL**: At the very top of the output, you MUST include the line: "IV Version: {iv_version}"
    3. The output should be formatted as a clean Markdown document.
    """
    
    try:
        response = model.generate_content(prompt)
        logger.info("Gemini response received.")
        return response.text
    except Exception as e:
        logger.error(f"Error generating content: {e}")
        return None

def upload_file(service, folder_id, filename, content, file_id=None):
    """Uploads a new file or updates an existing one."""
    media = MediaIoBaseUpload(io.BytesIO(content.encode('utf-8')), mimetype='text/plain', resumable=True)
    
    if file_id:
        logger.info(f"Updating existing file: {filename} (ID: {file_id})")
        service.files().update(
            fileId=file_id,
            media_body=media
        ).execute()
    else:
        logger.info(f"Creating new file: {filename}")
        file_metadata = {
            'name': filename,
            'parents': [folder_id],
            'mimeType': 'application/vnd.google-apps.document'
        }
        service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id'
        ).execute()

def main():
    logger.info("Starting User Research Agent...")
    service = authenticate_drive()
    
    # 1. Get IV Guide and Template
    logger.info("Step 1: Fetching IV Guide and Template...")
    notes_files = list_files(service, MEETING_NOTES_FOLDER_ID)
    
    iv_guide_file = next((f for f in notes_files if IV_GUIDE_FILENAME in f['name']), None)
    template_file = next((f for f in notes_files if TEMPLATE_FILENAME in f['name']), None)
    
    if not iv_guide_file:
        logger.error(f"Error: IV Guide '{IV_GUIDE_FILENAME}' not found in Meeting Notes folder.")
        return
    
    if not template_file:
        logger.error(f"Error: Template '{TEMPLATE_FILENAME}' not found in Meeting Notes folder.")
        return

    logger.info(f"Reading IV Guide: {iv_guide_file['name']}")
    iv_guide_content = get_file_content(service, iv_guide_file['id'], iv_guide_file['mimeType'])
    
    logger.info(f"Reading Template: {template_file['name']}")
    template_content = get_file_content(service, template_file['id'], template_file['mimeType'])

    current_iv_version = extract_version(iv_guide_content)
    
    if not current_iv_version:
        logger.error("CRITICAL ERROR: Could not extract 'IV Version' from the guide. Stopping to prevent errors.")
        return
    
    logger.info(f"Current IV Version: {current_iv_version}")

    # 2. List Transcripts
    logger.info("Step 2: Scanning transcripts...")
    transcript_files = list_files(service, TRANSCRIPTS_FOLDER_ID)
    
    # 3. Process Each Transcript
    logger.info("Step 3: Processing transcripts...")
    for t_file in transcript_files:
        parsed_t = parse_transcript_filename(t_file['name'])
        if not parsed_t:
            logger.debug(f"Skipping file (unknown format): {t_file['name']}")
            continue
            
        call_number = parsed_t['call_number']
        identifier = parsed_t['identifier']
        
        logger.info(f"Processing Call {call_number}...")
        
        # Find corresponding summary
        summary_file = next((f for f in notes_files if 
                             parse_summary_filename(f['name']) and 
                             parse_summary_filename(f['name'])['call_number'] == call_number), None)
        
        needs_update = False
        
        if not summary_file:
            logger.info(f"  - No summary found. Scheduled for generation.")
            needs_update = True
        else:
            # Check version
            summary_content = get_file_content(service, summary_file['id'], summary_file['mimeType'])
            summary_version = extract_version(summary_content)
            
            if summary_version != current_iv_version:
                logger.info(f"  - Version mismatch (Doc: {summary_version} vs Guide: {current_iv_version}). Scheduled for update.")
                needs_update = True
            else:
                logger.info(f"  - Up to date.")
        
        if needs_update:
            logger.info(f"  - Reading transcript...")
            transcript_content = get_file_content(service, t_file['id'], t_file['mimeType'])
            
            logger.info(f"  - Generating summary with Gemini...")
            new_summary = generate_summary(transcript_content, iv_guide_content, template_content, current_iv_version)
            
            if new_summary:
                summary_filename = f"Call {call_number} - Interview Summary {identifier}"
                file_id_to_update = summary_file['id'] if summary_file else None
                upload_file(service, MEETING_NOTES_FOLDER_ID, summary_filename, new_summary, file_id_to_update)
                logger.info(f"  - Success!")
            else:
                logger.error(f"  - Failed to generate summary.")

    logger.info("All tasks completed successfully.")

if __name__ == '__main__':
    main()
