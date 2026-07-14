# Therapy Notes Summarizer - Streamlit Python Application

This is a Streamlit-based therapy notes summarizer application that provides:
- Multi-page navigation (Home, Transcript, Summary)
- Audio file upload and processing (MP3, WAV, M4A)
- Speech-to-text transcription
- AI-powered session summarization
- Key entities extraction from therapy sessions

## Project Structure
- `app.py` - Main Streamlit application with multipage setup
- `pages/` - Individual page components
- `utils/` - Utility functions for audio processing and AI integration
- `requirements.txt` - Python dependencies
- `README.md` - Project documentation

## Development Guidelines
- Use Streamlit's multipage functionality for navigation
- Implement drag-and-drop file upload interface
- Follow modern UI patterns similar to the reference design
- Use session state for data persistence across pages