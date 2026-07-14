import os
import logging
import tempfile
from pydub import AudioSegment
from pydub.utils import which

log = logging.getLogger(__name__)

def process_audio_file(uploaded_file):
    """
    Process uploaded audio file and convert to format suitable for transcription
    
    Args:
        uploaded_file: Streamlit uploaded file object
        
    Returns:
        str: Path to processed audio file
    """
    try:
        # Allow an explicit ffmpeg binary to be provided via environment for
        # CI/dev scenarios where PATH is not modified. If set and valid, point
        # pydub at it. Otherwise fall back to searching PATH.
        ffmpeg_env = os.getenv('FFMPEG_BIN')
        if ffmpeg_env:
            if os.path.exists(ffmpeg_env):
                AudioSegment.converter = ffmpeg_env
            else:
                raise RuntimeError(
                    f"FFMPEG_BIN is set to '{ffmpeg_env}' but the file does not exist. "
                    "Please set FFMPEG_BIN to the full path to ffmpeg.exe, or install ffmpeg and add it to PATH."
                )

        # Ensure ffmpeg/avconv is available on the system. pydub relies on an
        # external binary (ffmpeg or avconv) for most file formats. If none is
        # available we raise a clear RuntimeError with install instructions.
        ffmpeg_available = bool(
            which('ffmpeg') or which('ffmpeg.exe') or which('avconv') or getattr(AudioSegment, 'converter', None)
        )
        if not ffmpeg_available:
            raise RuntimeError(
                "ffmpeg/avconv not found. Please install ffmpeg and add it to your PATH, or set the FFMPEG_BIN environment variable to the full path of ffmpeg.exe.\n"
                "Windows (Chocolatey): choco install ffmpeg -y\n"
                "Windows (winget): winget install --id=FFmpeg.FFmpeg -e\n"
                "Manual: https://ffmpeg.org/download.html"
            )
        # Create temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{uploaded_file.name.split('.')[-1]}") as tmp_file:
            tmp_file.write(uploaded_file.getvalue())
            temp_path = tmp_file.name
        
        # Load audio with pydub
        # Wrap in try/except to catch FileNotFoundError (WinError 2) from missing ffmpeg
        try:
            if uploaded_file.type == "audio/mp3" or uploaded_file.name.endswith('.mp3'):
                audio = AudioSegment.from_mp3(temp_path)
            elif uploaded_file.type == "audio/wav" or uploaded_file.name.endswith('.wav'):
                audio = AudioSegment.from_wav(temp_path)
            elif uploaded_file.type == "audio/m4a" or uploaded_file.name.endswith('.m4a'):
                audio = AudioSegment.from_file(temp_path, format="m4a")
            else:
                # Try to load as generic audio file
                audio = AudioSegment.from_file(temp_path)
        except (FileNotFoundError, OSError) as e:
            # This usually means ffmpeg/avconv is missing
            raise RuntimeError(
                "Audio processing failed — ffmpeg/avconv not found on your system.\n"
                "Please install ffmpeg:\n"
                "  - Windows (winget): winget install --id=FFmpeg.FFmpeg -e\n"
                "  - Windows (manual): https://ffmpeg.org/download.html\n"
                "  - Then set FFMPEG_BIN env var or add ffmpeg to PATH and restart."
            ) from e
        
        # Convert to WAV format for better compatibility
        output_path = temp_path.replace(temp_path.split('.')[-1], 'wav')
        audio.export(output_path, format="wav")
        
        # Clean up original temp file
        os.unlink(temp_path)
        
        return output_path
        
    except Exception as e:
        log.error("Error processing audio file: %s", e)
        raise

def get_audio_duration(audio_path):
    """
    Get duration of audio file in seconds
    
    Args:
        audio_path (str): Path to audio file
        
    Returns:
        float: Duration in seconds
    """
    try:
        audio = AudioSegment.from_file(audio_path)
        return len(audio) / 1000.0  # Convert milliseconds to seconds
    except Exception as e:
        return 0.0

def format_duration(seconds):
    """
    Format duration in seconds to human readable format
    
    Args:
        seconds (float): Duration in seconds
        
    Returns:
        str: Formatted duration string
    """
    minutes = int(seconds // 60)
    seconds = int(seconds % 60)
    return f"{minutes:02d}:{seconds:02d}"

def validate_audio_file(uploaded_file, max_size_mb=200):
    """
    Validate uploaded audio file
    
    Args:
        uploaded_file: Streamlit uploaded file object
        max_size_mb (int): Maximum file size in MB
        
    Returns:
        bool: True if valid, False otherwise
    """
    if not uploaded_file:
        return False
    
    # Check file size
    file_size_mb = len(uploaded_file.getvalue()) / (1024 * 1024)
    if file_size_mb > max_size_mb:
        log.warning("File size (%.1fMB) exceeds maximum allowed size (%dMB)", file_size_mb, max_size_mb)
        return False
    
    # Check file type
    allowed_types = ['audio/mp3', 'audio/wav', 'audio/m4a', 'audio/mpeg', 'audio/x-m4a']
    allowed_extensions = ['.mp3', '.wav', '.m4a']
    
    file_type_valid = uploaded_file.type in allowed_types
    extension_valid = any(uploaded_file.name.lower().endswith(ext) for ext in allowed_extensions)
    
    if not (file_type_valid or extension_valid):
        log.warning("Unsupported file format: %s", getattr(uploaded_file, "name", "?"))
        return False

    return True
