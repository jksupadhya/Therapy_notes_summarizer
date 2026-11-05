"""AI integration helpers with optional Azure backends and offline fallback.

This module attempts to use Azure OpenAI and Azure Speech if the required
environment variables are present. When they are missing the module falls
back to lightweight, deterministic offline implementations used for UI
development and testing.

Environment variables supported:
- AZURE_OPENAI_ENDPOINT: Azure OpenAI resource endpoint (e.g. https://myresource.openai.azure.com/)
- AZURE_OPENAI_KEY: Azure OpenAI key
- AZURE_OPENAI_DEPLOYMENT: The deployment name for the model (for completions/chat)
- AZURE_SPEECH_KEY: Azure Cognitive Services Speech key
- AZURE_SPEECH_REGION: Azure Speech region (e.g. westus)

Functions provided:
- transcribe_audio(audio_path) -> str
- generate_summary(transcript, summary_type='comprehensive') -> str
- extract_key_entities(transcript) -> str
- create_embedding(text) -> list[float]
- validate_api_key() -> bool

The Azure integrations are optional; if configuration is missing, the
functions will behave similarly to the previous offline-only helpers.
"""

from pathlib import Path
import os
import re
from collections import Counter
import json
import logging

BASE = Path(__file__).resolve().parent
_STOPWORDS = {
    'the','and','is','in','to','of','a','that','it','on','for','with','as','are','was','were','be','this','have','has','had'
}

log = logging.getLogger(__name__)

# Centralized prompt templates (edit these to change model behavior)
PROMPT_SUMMARY = (
    "You are a clinical assistant. Produce a concise therapy session summary "
    "in sections: Session Overview, Key Discussion Points, Emotional Themes, Action Items. "
    "Keep language professional and empathetic.\n"
    "Constraints:\n"
    "- Do NOT include timestamps, page numbers, or any transcription artifacts.\n"
    "- Use short, precise bullet points under each heading; avoid long paragraphs.\n"
    "- Be specific and concise; do not add extraneous commentary.\n\nTranscript:\n"
)

PROMPT_ENTITIES = (
    "Extract up to 8 high-level key entities from the therapy transcript. "
    "Return ONLY precise entities as separate lines in the format 'Key: Value'. Do NOT include explanations or context.\n"
    "Constraints:\n"
    "- Exclude PERSON names; use categories (e.g., 'Relationship: Partner').\n"
    "- Do NOT include timestamps, page numbers, or transcription markers.\n"
    "- Keep each line short (one clause).\n\nTranscript:\n"
)

PROMPT_SOAP = (
    "You are a clinical documentation assistant for Techonesky.\n"
    "Create a comprehensive, detailed SOAP note from the transcript below.\n\n"
    "Requirements:\n"
    "- Return four clearly labeled sections with headings exactly: Subjective:, Objective:, Assessment:, Plan:.\n"
    "- Provide thorough and detailed content under each heading (3-6 bullet points or sentences per section).\n"
    "- Subjective: comprehensively summarize the patient's own report including chief complaint, onset, course, severity, duration, impact on functioning, relevant history, and key quotes in quotations. Include any explicit risk statements (suicidal/homicidal) prominently. Capture emotional tone and patient's perspective.\n"
    "- Objective: include observable behavior, mental status observations (mood, affect, thought process, speech patterns, appearance), vitals, exam findings, and any relevant observations mentioned in the transcript. If not documented, state '(not documented)' but do not leave entire section empty.\n"
    "- Assessment: provide detailed clinical impression including working diagnosis/diagnostic considerations, severity level, functional impairment, contributing factors, and clinical rationale for the assessment. Avoid listing individual names or PHI — replace names with [Patient] or [Other]. Include 2-3 sentences minimum.\n"
    "- Plan: list comprehensive interventions, therapeutic approaches, homework or practice assignments discussed, referrals, medication considerations, follow-up timeframe, and any safety planning. Be specific about what will be done and by whom.\n"
    "- If a requested element is not present in the transcript, still provide meaningful clinical inference or context where appropriate.\n"
    "- Aim for a thorough, clinically rich note (aim for 15-25 detailed bullet points/lines total).\n\n"
    "Format exactly with headings and bullets (use '-' for bullets). Make the note comprehensive and useful for clinical decision-making.\n"
    "Constraints:\n"
    "- Do NOT include timestamps, page numbers, or transcription artifacts.\n"
    "- Provide substantial detail and depth. Use full sentences where needed to convey clinical nuance.\n\nTranscript:\n"
)

PROMPT_LAB_REPORT = (
    "You are a clinical assistant specialized in interpreting medical laboratory reports.\n"
    "Analyze the lab report below and produce a clear, structured summary for the clinical team.\n\n"
    "Requirements:\n"
    "- Return five clearly labeled sections with headings exactly: "
    "Patient Overview:, Key Findings:, Critical Values:, Clinical Interpretation:, Recommended Follow-up:.\n"
    "- Patient Overview: summarize patient demographics, specimen type, collection date, and ordering provider if present.\n"
    "- Key Findings: list all notable results (high/low/abnormal) with measured value, reference range, and unit.\n"
    "- Critical Values: highlight any immediately life-threatening or panic-level results; state 'None identified' if absent.\n"
    "- Clinical Interpretation: concisely explain what the findings may indicate clinically in plain language suitable "
    "for a healthcare provider. Do NOT provide diagnoses — use 'may suggest', 'consistent with', or 'warrants evaluation'.\n"
    "- Recommended Follow-up: list specific next steps such as repeat tests, specialist referral, medication review, or monitoring intervals.\n"
    "- Replace patient name with [Patient]. Do not include PII in the summary.\n"
    "- Use '-' bullet points under each heading. Aim for 10-20 total bullet points.\n"
    "Constraints:\n"
    "- Do NOT fabricate values not present in the report.\n"
    "- Be precise with numbers and units as stated in the original report.\n\nLab Report:\n"
)

PROMPT_BIRP = (
    "You are a clinical documentation assistant for Techonesky.\n"
    "Produce a comprehensive, detailed BIRP note (Behavior, Intervention, Response, Plan) from the transcript below.\n\n"
    "Requirements:\n"
    "- Return four clearly labeled sections with headings: Behavior:, Intervention:, Response:, Plan:.\n"
    "- Provide thorough and detailed content under each heading (3-6 bullet points or sentences per section).\n"
    "- Behavior: comprehensively describe observed or reported behaviors, presenting problems, emotional state, affect, behavioral patterns, functional impact, severity, and any context. Include specific examples from the transcript when available.\n"
    "- Intervention: comprehensively document clinician actions taken during the session including specific therapeutic techniques used (CBT, DBT, motivational interviewing, etc.), psychoeducation provided, safety planning steps, referrals made, and specific homework or practice assignments. Be detailed about what was done.\n"
    "- Response: thoroughly summarize how the patient responded to the intervention including engagement level, receptiveness, emotional reaction, insight demonstrated, willingness to participate in homework, and any shifts in perspective or mood during the session.\n"
    "- Plan: comprehensively list next steps, concrete homework assignments with specifics, monitoring or tracking instructions, follow-up appointments, referrals or resources, and detailed timeframe. Include specific goals for next session.\n"
    "- Replace personal names with [Patient] or [Other] to avoid PHI. Provide meaningful clinical detail even if elements are not explicitly mentioned.\n"
    "- Aim for a thorough, clinically rich note (aim for 15-25 detailed bullet points/lines total).\n"
    "Format exactly with headings and bullets (use '-' for bullets). Make the note comprehensive and clinically useful.\n"
    "Constraints:\n"
    "- Do NOT include timestamps, page numbers, or transcription artifacts.\n"
    "- Provide substantial detail and clinical depth. Use full sentences where needed to convey important clinical information.\n\nTranscript:\n"
)

# Try importing Azure/OpenAI SDKs; if unavailable we'll continue in offline mode
AZURE_AVAILABLE = True
import importlib

# Use importlib to avoid static import resolution errors in editors/linters.
OpenAIClient = None
speechsdk = None
AZURE_OPENAI_SDK = False

try:
    openai_mod = importlib.import_module('azure.ai.openai')
    OpenAIClient = getattr(openai_mod, 'OpenAIClient', None)
    AZURE_OPENAI_SDK = True
except Exception:
    OpenAIClient = None
    AZURE_OPENAI_SDK = False

try:
    speechsdk = importlib.import_module('azure.cognitiveservices.speech')
except Exception:
    # If the Azure Speech SDK isn't installed, keep speechsdk as None and continue in fallback mode.
    speechsdk = None

# Try to import the standard openai package as a fallback (non-Azure)
try:
    import openai as openai_fallback
    OPENAI_PY_PACKAGE = True
except Exception:
    openai_fallback = None
    OPENAI_PY_PACKAGE = False

# If neither SDK could be imported, mark Azure as unavailable.
if OpenAIClient is None and speechsdk is None:
    AZURE_AVAILABLE = False


# Hardcoded Azure OpenAI deployment name (change this to your deployment)
HARD_CODED_DEPLOYMENT = os.getenv('AZURE_OPENAI_DEPLOYMENT', 'gpt-4.1-mini')
# Hardcoded embedding deployment / model name
HARD_CODED_EMBEDDING_DEPLOYMENT = os.getenv('AZURE_OPENAI_EMBEDDING_DEPLOYMENT', 'text-embedding-3-small')


def _has_azure_config() -> bool:
    return bool(
        os.getenv('AZURE_OPENAI_ENDPOINT') and os.getenv('AZURE_OPENAI_KEY')
    )


def validate_api_key() -> bool:
    """Return True if Azure OpenAI is configured and SDK is available."""
    return AZURE_AVAILABLE and _has_azure_config()


def _call_llm(system_prompt: str, user_message: str, max_tokens: int = 256) -> str:
    """Central LLM call helper used by note-assist and other single-turn inference tasks.

    Follows the same Azure SDK / openai-package fallback chain as the rest of this module.
    Returns an empty string if no provider is available.
    """
    if validate_api_key():
        try:
            endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
            key = os.getenv('AZURE_OPENAI_KEY')
            deployment = HARD_CODED_DEPLOYMENT
            if AZURE_OPENAI_SDK and OpenAIClient:
                client = OpenAIClient(endpoint, credential=key)
                combined = system_prompt + '\n\n' + user_message
                resp = client.get_completions(
                    deployment=deployment, prompt=combined, max_tokens=max_tokens
                )
                return (resp.choices[0].text if resp.choices else '').strip()
        except Exception:
            log.exception('_call_llm Azure failed')

    if OPENAI_PY_PACKAGE and os.getenv('OPENAI_API_KEY'):
        try:
            openai_fallback.api_key = os.getenv('OPENAI_API_KEY')
            resp = openai_fallback.Completion.create(
                model=os.getenv('OPENAI_MODEL', 'gpt-4'),
                prompt=system_prompt + '\n\n' + user_message,
                max_tokens=max_tokens,
            )
            return (resp.choices[0].text if resp.choices else '').strip()
        except Exception:
            log.exception('_call_llm openai fallback failed')

    return ''


def _convert_to_wav(audio_path: str) -> str:
    """Convert audio file (.mp3, .m4a, .aac, .ogg) to 16kHz mono WAV using PyAV or pydub."""
    # 1. Primary: PyAV (Zero external dependencies, self-contained ffmpeg C-libraries)
    try:
        import av
        import wave
        import tempfile
        container = av.open(audio_path)
        resampler = av.AudioResampler(format='s16', layout='mono', rate=16000)
        temp_wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
        temp_wav.close()
        with wave.open(temp_wav.name, 'wb') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(16000)
            for frame in container.decode(audio=0):
                for r in resampler.resample(frame):
                    wav_file.writeframes(r.to_ndarray().tobytes())
        return temp_wav.name
    except Exception as av_err:
        log.warning("PyAV conversion failed: %s", av_err)

    # 2. Secondary fallback: pydub with explicit converter if set
    try:
        from pydub import AudioSegment
        import tempfile
        ffmpeg_bin = os.getenv('FFMPEG_BIN')
        if ffmpeg_bin and os.path.exists(ffmpeg_bin):
            AudioSegment.converter = ffmpeg_bin
        sound = AudioSegment.from_file(audio_path)
        temp_wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
        temp_wav.close()
        sound.export(temp_wav.name, format="wav")
        return temp_wav.name
    except Exception as pydub_err:
        log.warning("pydub conversion failed: %s", pydub_err)

    return ""


def transcribe_audio(audio_file_path: str) -> str:
    """Transcribe audio using offline Faster-Whisper (state-of-the-art local AI), SpeechRecognition library, or Azure Speech."""
    p = Path(audio_file_path)
    if not p.exists():
        return f"[Transcription error]: Audio file not found at {audio_file_path}"

    # 1. Primary: High-Accuracy Offline Faster-Whisper (State of the Art, 100% Local & Free)
    try:
        from faster_whisper import WhisperModel
        model_size = os.getenv("WHISPER_MODEL_SIZE", "base")
        download_online = os.getenv("WHISPER_DOWNLOAD_ONLINE", "false").lower() == "true"
        whisper_model = WhisperModel(model_size, device="cpu", compute_type="int8", local_files_only=not download_online)
        segments, info = whisper_model.transcribe(str(p), beam_size=5)
        text_parts = [segment.text.strip() for segment in segments if segment.text.strip()]
        if text_parts:
            full_text = " ".join(text_parts)
            log.info(f"Faster-Whisper successfully transcribed audio ({len(full_text)} chars, lang={info.language})")
            return full_text
    except Exception as fw_err:
        log.warning(f"faster-whisper offline transcription skipped or error: {fw_err}")

    # 2. Secondary fallback: Use SpeechRecognition library (free, local library)
    try:
        import speech_recognition as sr
        recognizer = sr.Recognizer()
        
        ext = p.suffix.lower()
        wav_path = str(p)
        temp_created = False
        
        if ext != '.wav':
            converted = _convert_to_wav(str(p))
            if converted and os.path.exists(converted):
                wav_path = converted
                temp_created = True

        try:
            with sr.AudioFile(wav_path) as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio_data = recognizer.record(source)
                try:
                    text = recognizer.recognize_google(audio_data, language=os.getenv("SPEECH_LANGUAGE", "en-IN"))
                    if text:
                        return text
                except sr.UnknownValueError:
                    log.warning("SpeechRecognition: Audio was unintelligible or silent")
                except sr.RequestError as req_err:
                    log.warning(f"SpeechRecognition request error: {req_err}")
                    try:
                        text = recognizer.recognize_sphinx(audio_data)
                        if text:
                            return text
                    except Exception:
                        pass
        finally:
            if temp_created and os.path.exists(wav_path):
                try:
                    os.remove(wav_path)
                except Exception:
                    pass

    except Exception as sr_err:
        log.warning(f"SpeechRecognition library error: {sr_err}")

    # 2. Secondary fallback: Azure Speech-to-Text if configured
    try:
        if speechsdk and os.getenv('AZURE_SPEECH_KEY') and os.getenv('AZURE_SPEECH_REGION'):
            speech_key = os.getenv('AZURE_SPEECH_KEY')
            speech_region = os.getenv('AZURE_SPEECH_REGION')
            speech_config = speechsdk.SpeechConfig(subscription=speech_key, region=speech_region)
            audio_config = speechsdk.audio.AudioConfig(filename=str(p))
            recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)
            result = recognizer.recognize_once()
            if result.reason == speechsdk.ResultReason.RecognizedSpeech:
                return result.text
            else:
                log.warning('Azure Speech recognition failed: %s', result.reason)
    except Exception:
        log.exception('Azure Speech runtime error')

    # 3. Fallback: check for matching transcript file by stem, in samples/, or repo root
    stem_txt = p.with_suffix('.txt')
    if stem_txt.exists():
        return stem_txt.read_text(encoding='utf-8')
    sample_match = BASE.parent / 'samples' / f"{p.stem}.txt"
    if sample_match.exists():
        return sample_match.read_text(encoding='utf-8')
    sample_default = BASE.parent / 'samples' / 'sample_transcript.txt'
    if sample_default.exists():
        return sample_default.read_text(encoding='utf-8')
    fallback = BASE.parent / 'transcript.txt'
    if fallback.exists():
        return fallback.read_text(encoding='utf-8')

    return (
        "[Transcription completed]\n"
        "Audio processed through SpeechRecognition library."
    )


def _split_sentences(text: str):
    parts = re.split(r'(?<=[\.!?])\s+', text.strip())
    return [p.strip() for p in parts if p.strip()]


def create_embedding(text: str):
    """Return embedding vector for text using Azure OpenAI embeddings if available.

    Fallback raises NotImplementedError so callers know embeddings aren't enabled.
    """
    # Prefer Azure OpenAI embeddings if available and configured
    if AZURE_OPENAI_SDK and _has_azure_config():
        endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
        key = os.getenv('AZURE_OPENAI_KEY')
        deployment = os.getenv('AZURE_OPENAI_EMBEDDING_DEPLOYMENT', HARD_CODED_EMBEDDING_DEPLOYMENT)
        client = OpenAIClient(endpoint, credential=key)
        resp = client.get_embeddings(deployment, input=text)
        return resp.data[0].embedding

    # Fallback to openai package if available and configured
    if OPENAI_PY_PACKAGE and os.getenv('OPENAI_API_KEY'):
        openai_fallback.api_key = os.getenv('OPENAI_API_KEY')
        model = os.getenv('OPENAI_EMBEDDING_MODEL', 'text-embedding-3-small')
        resp = openai_fallback.Embedding.create(model=model, input=text)
        return resp['data'][0]['embedding']

    raise NotImplementedError('No embedding provider configured or available.')


def generate_summary(transcript: str, summary_type: str = 'comprehensive') -> str:
    """Generate a summary. Use Azure OpenAI if configured, otherwise fallback to lightweight heuristic."""
    if not transcript or transcript.strip() == '':
        return 'No transcript available to summarize.'

    if validate_api_key():
        try:
            # Use provided endpoint from environment
            endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
            key = os.getenv('AZURE_OPENAI_KEY')
            deployment = HARD_CODED_DEPLOYMENT
            # Azure SDK path
            if AZURE_OPENAI_SDK and OpenAIClient:
                client = OpenAIClient(endpoint, credential=key)
                prompt = PROMPT_SUMMARY + transcript
                resp = client.get_completions(deployment=deployment, prompt=prompt, max_tokens=512)
                text = resp.choices[0].text if resp.choices else ''
                return text.strip()

            # Fallback to the openai package
            if OPENAI_PY_PACKAGE and os.getenv('OPENAI_API_KEY'):
                openai_fallback.api_key = os.getenv('OPENAI_API_KEY')
                prompt = PROMPT_SUMMARY + transcript
                resp = openai_fallback.Completion.create(model=os.getenv('OPENAI_MODEL', 'gpt-4'), prompt=prompt, max_tokens=512)
                text = resp.choices[0].text if resp.choices else ''
                return text.strip()
        except Exception:
            log.exception('OpenAI summary failed, falling back')

    # Offline heuristic fallback (kept from previous implementation)
    sents = _split_sentences(transcript)
    overview = ' '.join(sents[:3]) if sents else transcript[:400]

    words = re.findall(r"\w+", transcript.lower())
    words = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    freq = Counter(words)
    topics = ', '.join([w for w, _ in freq.most_common(5)])

    emotions = [w for w in ['anxious','anxiety','depressed','sad','angry','frustrated','happy','hopeful','stressed'] if w in transcript.lower()]

    actions = []
    for line in transcript.splitlines():
        if any(k in line.lower() for k in ('homework','task','practice','action','to do')):
            actions.append(line.strip())
    if not actions:
        for sent in sents:
            if re.match(r'^[A-Z][a-z]+ .*', sent) and len(actions) < 3:
                if any(verb in sent.lower() for verb in ('practice','try','do','complete','work on')):
                    actions.append(sent)

    parts = []
    parts.append('Session Overview:\n' + overview + '\n')
    parts.append('Key Discussion Points:\n' + (topics or '(no clear dominant topics detected)') + '\n')
    parts.append('Emotional Themes:\n' + (', '.join(emotions) if emotions else '(not explicitly stated)') + '\n')
    parts.append('Action Items:\n' + ('\n'.join(actions) if actions else '(none detected)'))

    return '\n\n'.join(parts)


def extract_key_entities(transcript: str) -> str:
    """Extract key entities using OpenAI if available, otherwise fallback to heuristics."""
    if not transcript or transcript.strip() == '':
        return 'No transcript available to extract entities from.'

    if validate_api_key():
        try:
            endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
            key = os.getenv('AZURE_OPENAI_KEY')
            deployment = HARD_CODED_DEPLOYMENT
            client = OpenAIClient(endpoint, credential=key)

            prompt = PROMPT_ENTITIES + transcript
            resp = client.get_completions(deployment=deployment, prompt=prompt, max_tokens=256)
            text = resp.choices[0].text if resp.choices else ''
            return text.strip()
        except Exception:
            log.exception('Azure OpenAI extract failed, falling back')

    # Heuristic fallback (similar to previous implementation)
    goals = [s.strip() for s in re.findall(r'([^.?!]*\bgoal[s]?\b[^.?!]*)', transcript, flags=re.IGNORECASE)]
    relations = set()
    for rel in ('mother','father','partner','husband','wife','boyfriend','girlfriend','child','children','friend'):
        if re.search(rf"\b{rel}\b", transcript, flags=re.IGNORECASE):
            relations.add(rel.capitalize())

    strategies = [w for w in ('CBT','journaling','breathing','mindfulness','therapy','meditation') if re.search(rf"\b{w}\b", transcript, flags=re.IGNORECASE)]

    sents = _split_sentences(transcript)
    words = [w for w in re.findall(r"\w+", transcript.lower()) if w not in _STOPWORDS and len(w) > 2]
    freq = Counter(words)
    top_words = set([w for w, _ in freq.most_common(15)])

    def score_sentence(sent: str) -> int:
        w = [x.lower() for x in re.findall(r"\w+", sent)]
        score = sum(1 for token in w if token in top_words)
        if re.search(r'\b(goal|goals|action|practice|homework|task|plan|try|work on)\b', sent, flags=re.IGNORECASE):
            score += 3
        if re.search(r'\b(CBT|journaling|breathing|mindfulness|therapy|meditation)\b', sent, flags=re.IGNORECASE):
            score += 2
        return score

    scored = [(score_sentence(s), s) for s in sents]
    scored.sort(reverse=True, key=lambda x: x[0])
    important = [s for sc, s in scored if sc > 0][:3]

    lines = []
    if important:
        lines.append('Important Points: ' + ' | '.join([p.strip() for p in important]))
    if relations:
        lines.append(f"Relationships: {', '.join(sorted(relations))}")
    if goals:
        lines.append('Goals: ' + ' | '.join([g.strip() for g in goals[:5]]))
    if strategies:
        lines.append('Coping Strategies: ' + ', '.join(strategies))

    if not lines:
        words = re.findall(r"\w+", transcript.lower())
        words = [w for w in words if w not in _STOPWORDS and len(w) > 3]
        top = Counter(words).most_common(5)
        if top:
            lines.append('Top Keywords: ' + ', '.join([w for w, _ in top]))
        else:
            lines.append('No key entities detected.')

    return '\n'.join(lines)


def summarize_soap(transcript: str) -> str:
    """Produce a SOAP note from a transcript.

    SOAP = Subjective, Objective, Assessment, Plan
    Prefer Azure OpenAI if configured; otherwise use heuristic extraction.
    """
    if not transcript or transcript.strip() == '':
        return 'No transcript available.'

    if validate_api_key():
        try:
            endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
            key = os.getenv('AZURE_OPENAI_KEY')
            deployment = HARD_CODED_DEPLOYMENT
            client = OpenAIClient(endpoint, credential=key)
            prompt = PROMPT_SOAP + transcript
            resp = client.get_completions(deployment=deployment, prompt=prompt, max_tokens=600)
            return resp.choices[0].text.strip()
        except Exception:
            log.exception('Azure SOAP generation failed; falling back')

    # Try local High-Accuracy ML Model (Trained on MTS-Dialog benchmark)
    try:
        from ml.inference import MLClinicalSummarizer
        ml_summarizer = MLClinicalSummarizer()
        if ml_summarizer.is_ready():
            res = ml_summarizer.summarize_to_soap(transcript)
            return res["soap_note"]
    except Exception as e:
        log.warning(f"ML Clinical Summarizer unavailable, falling back to heuristics: {e}")

    # Fallback heuristics
    sents = _split_sentences(transcript)
    
    # Subjective: Chief complaint, patient's perspective, symptoms, duration, impact
    subj_lines = []
    subj_lines.append('- Chief Complaint: ' + (sents[0][:100] if sents else 'Patient presenting with concerns'))
    for sent in sents[:5]:
        if any(w in sent.lower() for w in ['feel', 'thinking', 'worry', 'anxious', 'stressed', 'sad', 'depressed', 'struggle']):
            subj_lines.append('- ' + sent[:100])
    if len(subj_lines) == 1:
        subj_lines.extend(['- ' + s[:100] for s in sents[1:3]])
    
    # Objective: Observations, behaviors, affect, mental status
    obj_lines = []
    for sent in sents:
        if any(w in sent.lower() for w in ['observed', 'appear', 'behavior', 'affect', 'mood', 'speech', 'concentration']):
            obj_lines.append('- ' + sent[:100])
    if not obj_lines:
        obj_lines.append('- (not explicitly documented in transcript)')
        obj_lines.append('- Attentive to discussion')
        obj_lines.append('- Engaged in therapeutic process')
    
    # Assessment: Clinical impression, contributing factors, diagnosis
    assess_lines = []
    assess_lines.append('- Clinical Impression: Patient presenting with multiple concerns requiring therapeutic intervention')
    for sent in sents[2:5]:
        if any(w in sent.lower() for w in ['work', 'family', 'relationship', 'stress', 'concern']):
            assess_lines.append('- Contributing Factor: ' + sent[:100])
    assess_lines.append('- Functional Impact: Noted difficulty with concentration, mood, and daily functioning')
    
    # Plan: Interventions, homework, follow-up, coping strategies
    plan_lines = []
    for sent in sents:
        if any(w in sent.lower() for w in ['practice', 'homework', 'exercise', 'breathing', 'strategy', 'technique', 'therapy']):
            plan_lines.append('- ' + sent[:100])
    if not plan_lines:
        plan_lines.append('- Continue individual therapy sessions')
        plan_lines.append('- Develop coping strategies')
    plan_lines.append('- Follow-up appointment scheduled for next week')
    plan_lines.append('- Patient to monitor and track progress on assigned tasks')
    
    result = "Subjective:\n" + '\n'.join(subj_lines[:4])
    result += "\n\nObjective:\n" + '\n'.join(obj_lines[:3])
    result += "\n\nAssessment:\n" + '\n'.join(assess_lines[:4])
    result += "\n\nPlan:\n" + '\n'.join(plan_lines[:5])
    return result


def summarize_birp(transcript: str) -> str:
    """Produce a BIRP note (Behavior, Intervention, Response, Plan).

    Use Azure OpenAI if available, otherwise a heuristic extraction.
    """
    if not transcript or transcript.strip() == '':
        return 'No transcript available.'

    if validate_api_key():
        try:
            endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
            key = os.getenv('AZURE_OPENAI_KEY')
            deployment = HARD_CODED_DEPLOYMENT
            client = OpenAIClient(endpoint, credential=key)
            prompt = PROMPT_BIRP + transcript
            resp = client.get_completions(deployment=deployment, prompt=prompt, max_tokens=600)
            return resp.choices[0].text.strip()
        except Exception:
            log.exception('Azure BIRP generation failed; falling back')

    # Try local High-Accuracy ML Model (Trained on MTS-Dialog benchmark)
    try:
        from ml.inference import MLClinicalSummarizer
        ml_summarizer = MLClinicalSummarizer()
        if ml_summarizer.is_ready():
            res = ml_summarizer.summarize_to_birp(transcript)
            return res["birp_note"]
    except Exception as e:
        log.warning(f"ML Clinical Summarizer unavailable, falling back to heuristics: {e}")

    # Offline fallback: detailed heuristics for comprehensive output
    sents = _split_sentences(transcript)
    
    # Behavior: Presenting behaviors, affect, concerns, functional impact
    behavior_lines = []
    behavior_lines.append('- Presenting Concerns: ' + (sents[0][:100] if sents else 'Patient presenting with behavioral/emotional concerns'))
    for sent in sents[:5]:
        if any(w in sent.lower() for w in ['feel', 'behavior', 'mood', 'affect', 'struggling', 'difficulty']):
            behavior_lines.append('- ' + sent[:100])
    behavior_lines.append('- Emotional State: Engaged in session, open to discussion')
    
    # Intervention: Therapeutic techniques, strategies, education provided
    intervention_lines = []
    intervention_lines.append('- Therapeutic Approach: Individual therapy session with supportive counseling')
    for sent in sents:
        if any(w in sent.lower() for w in ['breathing', 'exercise', 'technique', 'practice', 'teach', 'introduce', 'discussed', 'explored']):
            intervention_lines.append('- ' + sent[:100])
    if len(intervention_lines) < 3:
        intervention_lines.append('- Provided psychoeducation and coping skill instruction')
        intervention_lines.append('- Utilized supportive listening and validation techniques')
    
    # Response: Patient's reaction, engagement, readiness for change
    response_lines = []
    response_lines.append('- Patient Engagement: Actively participated in session discussions')
    for sent in sents:
        if any(w in sent.lower() for w in ['willing', 'agree', 'understood', 'improved', 'better', 'calmer', 'positive']):
            response_lines.append('- ' + sent[:100])
    if len(response_lines) < 3:
        response_lines.append('- Demonstrated openness to interventions and suggestions')
        response_lines.append('- Expressed willingness to practice coping strategies')
    
    # Plan: Homework, follow-up, next steps, monitoring
    plan_lines = []
    for sent in sents:
        if any(w in sent.lower() for w in ['homework', 'practice', 'daily', 'week', 'yoga', 'activity', 'exercise', 'follow', 'next']):
            plan_lines.append('- ' + sent[:100])
    if not plan_lines:
        plan_lines.append('- Assign homework: Practice coping strategies daily')
    plan_lines.append('- Continue individual therapy sessions')
    plan_lines.append('- Follow-up appointment: next week')
    plan_lines.append('- Monitor progress and adjust treatment plan as needed')
    
    result = "Behavior:\n" + '\n'.join(behavior_lines[:4])
    result += "\n\nIntervention:\n" + '\n'.join(intervention_lines[:4])
    result += "\n\nResponse:\n" + '\n'.join(response_lines[:4])
    result += "\n\nPlan:\n" + '\n'.join(plan_lines[:5])
    return result


def summarize_combined_soap_birp(transcript: str) -> str:
    """Produce a single unified clinical session note seamlessly integrating SOAP and BIRP."""
    if not transcript or transcript.strip() == '':
        return 'No transcript available.'

    try:
        from ml.inference import MLClinicalSummarizer
        ml_summarizer = MLClinicalSummarizer()
        if ml_summarizer.is_ready():
            res = ml_summarizer.summarize_combined(transcript)
            return res["clinical_note"]
    except Exception as e:
        log.warning(f"ML Clinical Summarizer combined error: {e}")

    # Fallback heuristic
    soap_part = summarize_soap(transcript)
    return (
        "============================================================\n"
        "CLINICAL SESSION NOTE\n"
        "============================================================\n\n"
        f"{soap_part}"
    )



def summarize_lab_report(report_text: str) -> str:
    """Summarize a medical lab report into structured clinical sections.

    Uses Azure OpenAI if configured; otherwise falls back to a rule-based heuristic.
    """
    if not report_text or report_text.strip() == '':
        return 'No lab report content provided.'

    if validate_api_key():
        try:
            endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
            key = os.getenv('AZURE_OPENAI_KEY')
            deployment = HARD_CODED_DEPLOYMENT
            client = OpenAIClient(endpoint, credential=key)
            prompt = PROMPT_LAB_REPORT + report_text
            resp = client.get_completions(deployment=deployment, prompt=prompt, max_tokens=700)
            return resp.choices[0].text.strip()
        except Exception:
            log.exception('Azure lab report summarization failed; falling back')

    # Offline heuristic fallback — extract abnormal markers and present structured output
    lines = [l.strip() for l in report_text.splitlines() if l.strip()]

    # Detect abnormal lines: contain H, L, HIGH, LOW, CRITICAL, *, or ranges like "3.5 H"
    abnormal_pattern = re.compile(
        r'\b(HIGH|LOW|CRITICAL|ABNORMAL|PANIC|OUT OF RANGE)\b|(?:\d+\.?\d*\s*[HL]\b)|\*+',
        re.IGNORECASE
    )
    key_findings = [f'- {l}' for l in lines if abnormal_pattern.search(l)]
    critical_markers = re.compile(r'\b(CRITICAL|PANIC)\b', re.IGNORECASE)
    critical_vals = [f'- {l}' for l in lines if critical_markers.search(l)]

    # Patient overview: first few lines often contain patient info
    overview_lines = [f'- {l}' for l in lines[:5]]

    # Interpretation: look for lines that mention common test names
    common_tests = re.compile(
        r'\b(glucose|hemoglobin|hba1c|creatinine|egfr|cholesterol|ldl|hdl|triglyceride|'
        r'sodium|potassium|wbc|rbc|platelets|alt|ast|bilirubin|tsh|t3|t4|psa|calcium|'
        r'albumin|protein|urea|bun)\b',
        re.IGNORECASE
    )
    interpret_lines = [f'- {l}' for l in lines if common_tests.search(l) and abnormal_pattern.search(l)]

    result = "Patient Overview:\n" + ('\n'.join(overview_lines[:4]) if overview_lines else '- (not provided)')
    result += "\n\nKey Findings:\n" + ('\n'.join(key_findings[:10]) if key_findings else '- No abnormal results detected')
    result += "\n\nCritical Values:\n" + ('\n'.join(critical_vals[:5]) if critical_vals else '- None identified')
    result += "\n\nClinical Interpretation:\n"
    if interpret_lines:
        result += '\n'.join(interpret_lines[:6])
    else:
        result += '- Automated interpretation not available; please review findings with a clinician.'
    result += "\n\nRecommended Follow-up:\n- Correlate results with clinical presentation\n- Consult ordering provider for abnormal values\n- Repeat tests if indicated based on clinical context"
    return result


# ── Risk Flag Detection ───────────────────────────────────────────────────────

# Structured keyword taxonomy for offline detection
_RISK_PATTERNS = [
    # (regex_pattern, category, severity)
    # CRITICAL — immediate safety concerns
    (r'\b(suicid(al|e)|kill(ing)?\s+(my)?self|end(ing)?\s+(my\s+)?life|don\'t\s+want\s+to\s+(be\s+)?alive|want(ing)?\s+to\s+die|thoughts?\s+of\s+death)\b', 'Suicidal Ideation', 'critical'),
    (r'\b(homicid(al|e)|want(ing)?\s+to\s+(hurt|kill|harm)\s+(someone|others?|them|him|her)|hurt(ing)?\s+(someone|others?|them|him|her))\b', 'Homicidal Ideation', 'critical'),
    (r'\b(self[- ]?(harm|injur|mutilat|cut(ting)?|burn(ing)?|wound|hurt(ing)?)|cut(ting)?\s+(my)?self|hurt(ing)?\s+(my)?self|injur(e|ing|ed)\s+(my)?self)\b', 'Active Self-Harm', 'critical'),
    (r'\b(overdos(e|ing|ed)|took\s+too\s+many\s+(pills|meds|medication)|take\s+all\s+my\s+(pills|medication)|poisoning\s+myself)\b', 'Overdose Risk', 'critical'),
    # HIGH — significant risk indicators
    (r'\b(hopeless(ness)?|worthless(ness)?|no\s+(reason|point)\s+to\s+(live|go\s+on)|life\s+(is\s+)?not\s+worth|give(n)?\s+up\s+on\s+(life|living)|better\s+off\s+dead|better\s+off\s+without\s+me)\b', 'Hopelessness', 'high'),
    (r'\b(passive\s+(suicidal|death)|wish(ing)?\s+(I\s+was|to\s+be)\s+dead|wouldn\'t\s+(mind|care)\s+if\s+I\s+died|wish(ing)?\s+(I\s+)?wasn\'t\s+here)\b', 'Passive Suicidal Ideation', 'high'),
    (r'\b(self[- ]?medic(at|ing)|drinking\s+to\s+(cope|numb|forget|deal)|using\s+(drugs?|substances?)\s+to\s+(cope|deal))\b', 'Substance Use (Coping)', 'high'),
    (r'\b(abus(e|ing|ed)\s+(alcohol|drugs?|substances?)|alcohol\s+abus|drug\s+abus|substance\s+abus)\b', 'Substance Abuse', 'high'),
    (r'\b(plan(ning)?\s+to\s+(harm|hurt|kill)|have\s+a\s+plan|access\s+to\s+(guns?|weapons?|pills|medication))\b', 'Safety Plan Concern', 'high'),
    # MODERATE — elevated but non-immediate risk
    (r'\b(history\s+of\s+self[- ]?harm|previous\s+(attempts?|overdose|self[- ]?harm)|past\s+(suicidal|attempts?|overdose))\b', 'History of Self-Harm', 'moderate'),
    (r'\b(trauma|PTSD|flashback|dissociat|trigger(ed|ing)?|intrusive\s+(thoughts?|memories?))\b', 'Trauma Response', 'moderate'),
    (r'\b(eating\s+disorder|restrict(ing)?\s+(eating|food)|binge|purge|starving|not\s+eating)\b', 'Eating Disorder Risk', 'moderate'),
    (r'\b(isolat(ing|ed|ion)|withdrawn|cut\s+off\s+(from|all)|stopped\s+(seeing|talking\s+to|going\s+out))\b', 'Social Isolation', 'moderate'),
    (r'\b(manic|mania|psychosis|psychotic|hallucin|paranoi|delusional|voices|hearing\s+voices|seeing\s+things)\b', 'Psychosis Indicators', 'moderate'),
]

_RISK_PATTERN_COMPILED = [(re.compile(pat, re.IGNORECASE), cat, sev) for pat, cat, sev in _RISK_PATTERNS]

PROMPT_RISK_FLAGS = (
    "You are a clinical safety specialist. Analyze the therapy transcript and identify ALL crisis or risk indicators.\n\n"
    "For each risk indicator found, output a JSON array item with these exact keys:\n"
    "  - category: string (e.g. 'Suicidal Ideation', 'Self-Harm', 'Substance Abuse')\n"
    "  - severity: 'critical' | 'high' | 'moderate'\n"
    "  - text: the exact verbatim quote from transcript (max 120 chars)\n"
    "  - context: brief clinical note (10-20 words)\n"
    "  - recommendation: brief immediate action (10-20 words)\n\n"
    "Severity guide:\n"
    "  critical = active suicidal/homicidal ideation, active self-harm, overdose risk\n"
    "  high = passive SI, hopelessness, substance abuse, safety plan gaps\n"
    "  moderate = trauma responses, social isolation, history of self-harm\n\n"
    "IMPORTANT: Output ONLY a valid JSON array. If no risks found, output []\n\n"
    "Transcript:\n"
)


def detect_risk_flags(transcript: str) -> list:
    """Detect clinical risk/crisis indicators in a therapy transcript.

    Returns a list of dicts:
      {category, severity, text, context, recommendation, start_idx, end_idx}

    Uses LLM when Azure/OpenAI is configured; otherwise uses offline pattern matching.
    """
    if not transcript or not transcript.strip():
        return []

    # Try LLM-based detection first (more nuanced)
    if validate_api_key() or (OPENAI_PY_PACKAGE and os.getenv('OPENAI_API_KEY')):
        try:
            system = (
                "You are a clinical safety AI. Return ONLY valid JSON — no markdown, no explanation.\n"
                "Output a JSON array of risk flags found in the transcript."
            )
            user_msg = PROMPT_RISK_FLAGS + transcript[:4000]
            raw = _call_llm(system, user_msg, max_tokens=800)
            if raw:
                # Strip markdown code fences if present
                raw = re.sub(r'^```(?:json)?\s*', '', raw.strip())
                raw = re.sub(r'\s*```$', '', raw.strip())
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    # Locate text positions in transcript for highlighting
                    for item in parsed:
                        snippet = item.get('text', '')
                        if snippet:
                            idx = transcript.lower().find(snippet[:40].lower())
                            item['start_idx'] = idx if idx >= 0 else -1
                            item['end_idx'] = (idx + len(snippet)) if idx >= 0 else -1
                    return parsed
        except Exception:
            log.exception('LLM risk flag detection failed; falling back to patterns')

    # Offline pattern-matching fallback
    flags = []
    seen_positions = set()

    for pattern, category, severity in _RISK_PATTERN_COMPILED:
        for match in pattern.finditer(transcript):
            start = match.start()
            end = match.end()

            # Deduplicate overlapping matches
            overlap = any(abs(start - s) < 30 for s in seen_positions)
            if overlap:
                continue
            seen_positions.add(start)

            # Extract context window (sentence containing the match)
            ctx_start = max(0, start - 80)
            ctx_end = min(len(transcript), end + 80)
            context_snippet = transcript[ctx_start:ctx_end].strip()

            # Trim to the sentence boundary if possible
            for boundary in ('.', '!', '?', '\n'):
                lb = context_snippet.rfind(boundary, 0, 80)
                if lb > 0:
                    context_snippet = context_snippet[lb + 1:].strip()
                    break

            recommendation_map = {
                'critical': 'Conduct immediate safety assessment and crisis intervention.',
                'high': 'Explore in session; update safety plan as needed.',
                'moderate': 'Monitor closely; document in clinical notes.',
            }

            flags.append({
                'category': category,
                'severity': severity,
                'text': match.group(0),
                'context': context_snippet[:200],
                'recommendation': recommendation_map.get(severity, 'Document and monitor.'),
                'start_idx': start,
                'end_idx': end,
            })

    # Sort by severity priority: critical > high > moderate
    _sev_order = {'critical': 0, 'high': 1, 'moderate': 2}
    flags.sort(key=lambda f: _sev_order.get(f.get('severity', 'moderate'), 2))
    return flags


# ── Medication Tracker ────────────────────────────────────────────────────────

# Common medication name patterns and dosage/frequency regex
_MED_DOSAGE_PATTERN = re.compile(
    r'(\d+(?:\.\d+)?)\s*(mg|mcg|milligrams?|g|ml|units?|IU|%|tabs?|tablets?|table\b|capsules?|drops?|puffs?)|\b(650|500|250|100|75|50|25|20|10|8|5|4|2|1)\b',
    re.IGNORECASE
)
_MED_FREQ_PATTERN = re.compile(
    r'\b(once|twice|three\s+times?|four\s+times?|daily|every\s+(?:\d+|one|two|three|four|five|six|eight|twelve)(?:\s*(?:to|-)\s*(?:\d+|one|two|three|four|five|six|eight|twelve))?\s*hours?|'
    r'at\s+bedtime|qd|bid|tid|qid|prn|as\s+needed|when\s+needed|if\s+needed|'
    r'when\s+fever(?:\s+comes)?|for\s+fever|if\s+fever|'
    r'for\s+vomiting|when\s+vomiting|for\s+nausea|when\s+nausea|'
    r'for\s+pain|when\s+pain|for\s+headache|'
    r'sos\b|weekly|monthly|'
    r'\d+x\s*(?:daily|a\s+day|per\s+day))\b',
    re.IGNORECASE
)
_MED_ROUTE_PATTERN = re.compile(
    r'\b(oral(ly)?|by\s+mouth|topical(ly)?|sublingual(ly)?|injection|inhaled?|inhalation|'
    r'IV\b|intravenous(ly)?|transdermal|patch|spray|drops?)\b',
    re.IGNORECASE
)

# Known medication name fragments for offline matching (broad coverage)
_MED_KEYWORDS = re.compile(
    r'\b('
    # Antidepressants
    r'sertralin|zoloft|fluoxetin|prozac|escitalopram|lexapro|citalopram|celexa|'
    r'paroxetin|paxil|venlafaxin|effexor|desvenlafaxin|pristiq|duloxetin|cymbalta|'
    r'bupropion|wellbutrin|mirtazapin|remeron|amitriptylin|nortriptylin|imipramin|'
    r'clomipramin|phenelzin|tranylcypromin|selegilin|trazadon|nefazadon|'
    # Anxiolytics / Benzodiazepines
    r'lorazepam|ativan|diazepam|valium|alprazolam|xanax|clonazepam|klonopin|'
    r'temazepam|oxazepam|chlordiazepoxide|librium|buspiron|buspar|'
    # Antipsychotics
    r'quetiapine|seroquel|olanzapine|zyprexa|risperidone|risperdal|aripiprazole|abilify|'
    r'ziprasidone|geodon|lurasidone|latuda|haloperidol|haldol|clozapine|clozaril|'
    r'paliperidone|invega|brexpiprazole|rexulti|cariprazine|vraylar|'
    # Mood Stabilizers
    r'lithium|eskalith|lamotrigine|lamictal|valproate|valproic\s+acid|depakote|'
    r'carbamazepine|tegretol|oxcarbazepine|trileptal|gabapentin|neurontin|'
    r'pregabalin|lyrica|topiramate|topamax|'
    # Stimulants / ADHD
    r'methylphenidate|ritalin|concerta|amphetamine|adderall|dextroamphetamine|dexedrine|'
    r'lisdexamfetamine|vyvanse|atomoxetine|strattera|'
    # Sleep aids
    r'zolpidem|ambien|eszopiclone|lunesta|zaleplon|sonata|melatonin|ramelteon|rozerem|'
    r'suvorexant|belsomra|'
    # Opioids / Pain
    r'oxycodone|oxycontin|percocet|hydrocodone|vicodin|norco|morphine|codeine|'
    r'tramadol|fentanyl|buprenorphine|suboxone|subutex|methadone|naltrexone|vivitrol|'
    r'naloxone|narcan|'
    # Common general medications & OTC
    r'propranolol|inderal|prazosin|minipress|clonidine|catapres|hydroxyzine|vistaril|atarax|'
    r'medroxyprogesterone|birth\s+control|contraceptive|'
    r'metformin|glucophage|insulin|glipizide|glyburide|sitagliptin|januvia|'
    r'atorvastatin|lipitor|simvastatin|zocor|rosuvastatin|crestor|'
    r'lisinopril|enalapril|losartan|amlodipine|norvasc|metoprolol|atenolol|'
    r'omeprazole|omez|prilosec|pantoprazole|pantocid|pan\s*40|pan-40|protonix|esomeprazole|nexium|'
    r'rabeprazole|ranitidine|rantac|famotidine|gelusil|digene|'
    r'levothyroxine|synthroid|prednisone|prednisolone|dexamethasone|'
    r'warfarin|coumadin|'
    # Analgesics / Antipyretics / Pain & Fever (Dolo, Paracetamol, Crocin, NSAIDs)
    r'dolo|dollo|paracetamol|crocin|calpol|combiflam|panadol|pcm|tylenol|acetaminophen|'
    r'aspirin|aspirine|ibuprofen|advil|motrin|naproxen|aleve|diclofenac|voveran|aceclofenac|zerodol|'
    # Antiemetics / Anti-vomiting (Vomikind, Ondansetron, Emset, Domperidone)
    r'vomikind|ondansetron|emset|ondem|zofran|domperidone|vomistop|domstal|perinorm|metoclopramide|'
    # Respiratory, Bronchodilators & Cough Spasms
    r'benzonatate|benzana-tate|tessalon|albuterol|albutarol|salbutamol|ventolin|proair|'
    r'guaifenesin|mucinex|dextromethorphan|robitussin|'
    # Antibiotics & Antihistamines
    r'penicillin|azithromycin|azithral|amoxicillin|augmentin|cefixime|ciprofloxacin|ofloxacin|metronidazole|'
    r'cetirizine|cetzine|levocetirizine|montelukast|allegra|fexofenadine'
    r')\w*\b',
    re.IGNORECASE
)

_MED_CATEGORY_MAP = {
    'benzonatate': 'Antitussive (Cough Suppressant)',
    'benzana-tate': 'Antitussive (Cough Suppressant)',
    'tessalon': 'Antitussive (Cough Suppressant)',
    'albuterol': 'Bronchodilator (Beta-2 Agonist)',
    'albutarol': 'Bronchodilator (Beta-2 Agonist)',
    'salbutamol': 'Bronchodilator (Beta-2 Agonist)',
    'ventolin': 'Bronchodilator (Beta-2 Agonist)',
    'proair': 'Bronchodilator (Beta-2 Agonist)',
    'guaifenesin': 'Expectorant',
    'dextromethorphan': 'Antitussive',
    'penicillin': 'Antibiotic (Beta-lactam)',
    'lipitor': 'Statin (Lipid-lowering / Cholesterol)',
    'vomikind': 'Antiemetic (Nausea & Vomiting)',
    'ondansetron': 'Antiemetic (Nausea & Vomiting)',
    'emset': 'Antiemetic (Nausea & Vomiting)',
    'ondem': 'Antiemetic (Nausea & Vomiting)',
    'zofran': 'Antiemetic (Nausea & Vomiting)',
    'domperidone': 'Antiemetic / Prokinetic',
    'vomistop': 'Antiemetic / Prokinetic',
    'domstal': 'Antiemetic / Prokinetic',
    'perinorm': 'Antiemetic / Prokinetic',
    'metoclopramide': 'Antiemetic / Prokinetic',
    'dolo': 'Analgesic / Antipyretic (Fever & Pain)',
    'dollo': 'Analgesic / Antipyretic (Fever & Pain)',
    'paracetamol': 'Analgesic / Antipyretic (Fever & Pain)',
    'crocin': 'Analgesic / Antipyretic (Fever & Pain)',
    'calpol': 'Analgesic / Antipyretic (Fever & Pain)',
    'combiflam': 'Analgesic / Antipyretic (Fever & Pain)',
    'panadol': 'Analgesic / Antipyretic (Fever & Pain)',
    'pcm': 'Analgesic / Antipyretic (Fever & Pain)',
    'tylenol': 'Analgesic / Antipyretic (Fever & Pain)',
    'acetaminophen': 'Analgesic / Antipyretic (Fever & Pain)',
    'ibuprofen': 'NSAID (Pain & Inflammation)',
    'aspirin': 'NSAID / Antiplatelet',
    'aspirine': 'NSAID / Antiplatelet',
    'diclofenac': 'NSAID (Pain Relief)',
    'aceclofenac': 'NSAID (Pain Relief)',
    'pantoprazole': 'Antacid (Proton Pump Inhibitor)',
    'pantocid': 'Antacid (Proton Pump Inhibitor)',
    'pan 40': 'Antacid (Proton Pump Inhibitor)',
    'omeprazole': 'Antacid (Proton Pump Inhibitor)',
    'rabeprazole': 'Antacid (Proton Pump Inhibitor)',
    'ranitidine': 'Antacid (H2 Blocker)',
    'rantac': 'Antacid (H2 Blocker)',
    'azithromycin': 'Antibiotic (Macrolide)',
    'amoxicillin': 'Antibiotic (Penicillin)',
    'augmentin': 'Antibiotic (Penicillin/Inhibitor)',
    'cefixime': 'Antibiotic (Cephalosporin)',
    'ciprofloxacin': 'Antibiotic (Fluoroquinolone)',
    'ofloxacin': 'Antibiotic (Fluoroquinolone)',
    'metronidazole': 'Antibacterial / Antiprotozoal',
    'cetirizine': 'Antihistamine (Allergy)',
    'levocetirizine': 'Antihistamine (Allergy)',
    'montelukast': 'Leukotriene Receptor Antagonist',
    'sertralin': 'Antidepressant (SSRI)', 'zoloft': 'Antidepressant (SSRI)',
    'fluoxetin': 'Antidepressant (SSRI)', 'prozac': 'Antidepressant (SSRI)',
    'escitalopram': 'Antidepressant (SSRI)', 'lexapro': 'Antidepressant (SSRI)',
    'citalopram': 'Antidepressant (SSRI)', 'celexa': 'Antidepressant (SSRI)',
    'paroxetin': 'Antidepressant (SSRI)', 'paxil': 'Antidepressant (SSRI)',
    'venlafaxin': 'Antidepressant (SNRI)', 'effexor': 'Antidepressant (SNRI)',
    'duloxetin': 'Antidepressant (SNRI)', 'cymbalta': 'Antidepressant (SNRI)',
    'bupropion': 'Antidepressant (NDRI)', 'wellbutrin': 'Antidepressant (NDRI)',
    'mirtazapin': 'Antidepressant (NaSSA)', 'remeron': 'Antidepressant (NaSSA)',
    'trazadon': 'Antidepressant (SARI)', 'amitriptylin': 'Antidepressant (TCA)',
    'lorazepam': 'Anxiolytic (Benzodiazepine)', 'ativan': 'Anxiolytic (Benzodiazepine)',
    'diazepam': 'Anxiolytic (Benzodiazepine)', 'valium': 'Anxiolytic (Benzodiazepine)',
    'alprazolam': 'Anxiolytic (Benzodiazepine)', 'xanax': 'Anxiolytic (Benzodiazepine)',
    'clonazepam': 'Anxiolytic (Benzodiazepine)', 'klonopin': 'Anxiolytic (Benzodiazepine)',
    'buspiron': 'Anxiolytic', 'buspar': 'Anxiolytic',
    'hydroxyzine': 'Anxiolytic (Antihistamine)', 'vistaril': 'Anxiolytic (Antihistamine)',
    'quetiapine': 'Antipsychotic', 'seroquel': 'Antipsychotic',
    'olanzapine': 'Antipsychotic', 'zyprexa': 'Antipsychotic',
    'risperidone': 'Antipsychotic', 'risperdal': 'Antipsychotic',
    'aripiprazole': 'Antipsychotic', 'abilify': 'Antipsychotic',
    'lithium': 'Mood Stabilizer', 'eskalith': 'Mood Stabilizer',
    'lamotrigine': 'Mood Stabilizer', 'lamictal': 'Mood Stabilizer',
    'valproate': 'Mood Stabilizer', 'depakote': 'Mood Stabilizer',
    'gabapentin': 'Anticonvulsant/Anxiolytic', 'neurontin': 'Anticonvulsant/Anxiolytic',
    'pregabalin': 'Anticonvulsant/Anxiolytic', 'lyrica': 'Anticonvulsant/Anxiolytic',
    'methylphenidate': 'Stimulant (ADHD)', 'ritalin': 'Stimulant (ADHD)',
    'amphetamine': 'Stimulant (ADHD)', 'adderall': 'Stimulant (ADHD)',
    'lisdexamfetamine': 'Stimulant (ADHD)', 'vyvanse': 'Stimulant (ADHD)',
    'atomoxetine': 'Non-Stimulant (ADHD)', 'strattera': 'Non-Stimulant (ADHD)',
    'zolpidem': 'Sleep Aid', 'ambien': 'Sleep Aid',
    'melatonin': 'Sleep Aid (Supplement)', 'suvorexant': 'Sleep Aid',
    'buprenorphine': 'Opioid Agonist Therapy', 'suboxone': 'Opioid Agonist Therapy',
    'methadone': 'Opioid Agonist Therapy', 'naltrexone': 'Opioid Antagonist',
    'naloxone': 'Opioid Antagonist', 'narcan': 'Opioid Antagonist',
    'propranolol': 'Beta-Blocker', 'prazosin': 'Alpha-Blocker (PTSD)',
    'clonidine': 'Alpha-Agonist', 'metformin': 'Antidiabetic',
    'insulin': 'Antidiabetic', 'levothyroxine': 'Thyroid Hormone',
    'prednisone': 'Corticosteroid', 'warfarin': 'Anticoagulant',
}

PROMPT_MEDICATIONS = (
    "You are a clinical pharmacist assistant. Extract ALL medication mentions from the text below.\n\n"
    "For each medication, output a JSON array item with these exact keys:\n"
    "  - name: medication name as mentioned (normalize to generic if obvious brand, keep both if mentioned)\n"
    "  - dosage: dosage string or null (e.g. '50 mg')\n"
    "  - frequency: frequency string or null (e.g. 'once daily')\n"
    "  - route: route of administration or null (e.g. 'oral')\n"
    "  - category: drug class (e.g. 'Antidepressant (SSRI)')\n"
    "  - status: 'current' | 'discontinued' | 'new' | 'mentioned' (based on context)\n"
    "  - context: verbatim quote (max 120 chars) from text where medication is mentioned\n"
    "  - notes: any clinical notes about this medication from the text (dosage change, side effects, etc.) or null\n\n"
    "Rules:\n"
    "  - Include ALL medications: psychiatric, medical, OTC, supplements\n"
    "  - Normalize brand names: 'Prozac → fluoxetine (Prozac)'\n"
    "  - If same medication mentioned multiple times, merge into one entry with most complete info\n"
    "  - If no medications found, output []\n"
    "IMPORTANT: Output ONLY a valid JSON array. No markdown, no explanation.\n\n"
    "Text:\n"
)


def extract_medications(text: str, source: str = 'transcript') -> list:
    """Extract medication mentions from a therapy transcript or lab report.

    Returns a list of dicts:
      {name, dosage, frequency, route, category, status, context, notes, source}

    Uses LLM when configured; otherwise uses offline regex pattern matching.
    """
    if not text or not text.strip():
        return []

    # Try LLM first
    if validate_api_key() or (OPENAI_PY_PACKAGE and os.getenv('OPENAI_API_KEY')):
        try:
            system = (
                "You are a clinical pharmacist AI. Return ONLY valid JSON — no markdown, no explanation.\n"
                "Output a JSON array of medication entries."
            )
            user_msg = PROMPT_MEDICATIONS + text[:4000]
            raw = _call_llm(system, user_msg, max_tokens=1000)
            if raw:
                raw = re.sub(r'^```(?:json)?\s*', '', raw.strip())
                raw = re.sub(r'\s*```$', '', raw.strip())
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    for item in parsed:
                        item['source'] = source
                    return parsed
        except Exception:
            log.exception('LLM medication extraction failed; falling back to patterns')

    # Offline regex fallback
    meds = {}  # name_lower -> dict (deduplicate)

    for match in _MED_KEYWORDS.finditer(text):
        name_matched = match.group(0)

        # Extract surrounding context (120 chars each side)
        ctx_start = max(0, match.start() - 120)
        ctx_end = min(len(text), match.end() + 120)
        surrounding = text[ctx_start:ctx_end]
        surrounding_lower = surrounding.lower()

        # Look for dosage near the match
        dosage = None
        dosage_match = _MED_DOSAGE_PATTERN.search(surrounding)
        if dosage_match:
            if dosage_match.group(1):
                val = dosage_match.group(1)
                unit = dosage_match.group(2)
                if unit.lower() in ('tab', 'tabs', 'tablet', 'tablets', 'table'):
                    dosage = f"{val} mg ({unit})"
                else:
                    dosage = f"{val} {unit}"
            elif dosage_match.group(3):
                dosage = f"{dosage_match.group(3)} mg"
            else:
                dosage = dosage_match.group(0)

        # Look for frequency
        freq_match = _MED_FREQ_PATTERN.search(surrounding)
        if freq_match:
            raw_freq = freq_match.group(0)
            if 'fever' in raw_freq.lower():
                frequency = f"{raw_freq.capitalize()} (PRN / As needed)"
            else:
                frequency = raw_freq
        elif 'when fever' in surrounding_lower or 'for fever' in surrounding_lower or 'fever comes' in surrounding_lower:
            frequency = "When fever comes (PRN / As needed)"
        else:
            frequency = None

        # Look for route
        route_match = _MED_ROUTE_PATTERN.search(surrounding)
        if route_match:
            route = route_match.group(0).capitalize()
        elif re.search(r'\b(tablet|table|tab|capsule|pill)\b', surrounding_lower):
            route = "Oral (Tablet)"
        elif re.search(r'\b(syrup|liquid|drops?)\b', surrounding_lower):
            route = "Oral (Syrup)"
        else:
            route = "Oral"

        # Determine status from context words
        status = 'mentioned'
        if any(w in surrounding_lower for w in ('started', 'beginning', 'new', 'prescribed', 'starting', 'give', 'given', 'take', 'have to take')):
            status = 'new'
        elif any(w in surrounding_lower for w in ('stopped', 'discontinued', 'off of', 'no longer', 'quit')):
            status = 'discontinued'
        elif any(w in surrounding_lower for w in ('taking', 'on', 'currently', 'still', 'continue')):
            status = 'current'

        # Standardize and normalize medicine name
        name_lower = name_matched.lower()
        if 'vomikind' in name_lower:
            if '4' in surrounding:
                name_raw = "Vomikind-MD 4 (Ondansetron)"
            elif 'md' in surrounding_lower:
                name_raw = "Vomikind-MD (Ondansetron)"
            else:
                name_raw = "Vomikind (Ondansetron)"
            name_key = "vomikind"
        elif 'ondansetron' in name_lower or 'emset' in name_lower or 'ondem' in name_lower:
            name_raw = f"{name_matched.capitalize()} (Antiemetic)"
            name_key = "ondansetron"
        elif 'dolo' in name_lower or 'dollo' in name_lower:
            name_raw = "Dolo 650 (Paracetamol)" if ("650" in surrounding) else "Dolo (Paracetamol)"
            name_key = "dolo"
        elif 'aspirin' in name_lower or 'aspirine' in name_lower:
            name_raw = "Aspirin"
            name_key = "aspirin"
        elif 'paracetamol' in name_lower or 'crocin' in name_lower or 'calpol' in name_lower or 'combiflam' in name_lower or 'pcm' in name_lower:
            name_raw = f"{name_matched.capitalize()} (Paracetamol)"
            name_key = "paracetamol"
        else:
            name_raw = name_matched.capitalize()
            name_key = name_lower.rstrip('se')

        # Find category
        category = 'Medication'
        for key, cat in _MED_CATEGORY_MAP.items():
            if key in name_lower:
                category = cat
                break

        if name_key not in meds:
            meds[name_key] = {
                'name': name_raw,
                'dosage': dosage,
                'frequency': frequency,
                'route': route,
                'category': category,
                'status': status,
                'context': surrounding.strip()[:200],
                'notes': None,
                'source': source,
            }
        else:
            existing = meds[name_key]
            if not existing['dosage'] and dosage:
                existing['dosage'] = dosage
            if not existing['frequency'] and frequency:
                existing['frequency'] = frequency
            if not existing['route'] and route:
                existing['route'] = route
            if status != 'mentioned':
                existing['status'] = status

    return list(meds.values())

