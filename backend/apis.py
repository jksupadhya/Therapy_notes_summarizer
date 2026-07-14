from fastapi import HTTPException, UploadFile, File, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from typing import Optional, List, Dict
import asyncio
import shutil
import os
import logging
import sys
import importlib.util
from pathlib import Path
import hashlib
import hmac
import secrets
import json
import uuid
from datetime import datetime

log = logging.getLogger(__name__)

# Import the root-level utils/ai_integration.py directly by file path so the
# backend always uses the single shared helper module under utils/.
ai_integration_path = Path(__file__).resolve().parent.parent / 'utils' / 'ai_integration.py'
spec = importlib.util.spec_from_file_location("root_ai_integration", ai_integration_path)
ai_integration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ai_integration)

# Import RAG module for QnA
try:
    from backend import rag
except ImportError:
    try:
        import rag
    except ImportError:
        rag = None
        log.warning("RAG module not available; QnA endpoint will not work")

# QnA cache (in-memory; stores {question_hash: {answer, sources, warnings}})
qna_cache = {}


class SummaryRequest(BaseModel):
    transcript: str
    summary_type: Optional[str] = "comprehensive"


class EntitiesRequest(BaseModel):
    transcript: str


class QnARequest(BaseModel):
    question: str
    transcript_id: str
    use_cache: bool = True


class LabReportRequest(BaseModel):
    report_text: str


class LoginRequest(BaseModel):
    username: str
    password: str


class AppointmentCreate(BaseModel):
    patient_name: str
    appointment_date: str          # ISO date string: YYYY-MM-DD
    appointment_time: str          # HH:MM (24-hour)
    appointment_type: str          # e.g. "Therapy Session"
    notes: Optional[str] = ""
    status: Optional[str] = "scheduled"   # scheduled | completed | cancelled | no-show
    session_id: Optional[str] = None


class AppointmentUpdate(BaseModel):
    patient_name: Optional[str] = None
    appointment_date: Optional[str] = None
    appointment_time: Optional[str] = None
    appointment_type: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class NoteAssistRequest(BaseModel):
    note_type: str                  # "soap" | "birp"
    section: str                    # e.g. "Subjective", "Behavior"
    current_text: str               # what the clinician has typed so far
    transcript: str                 # full session transcript for context


class SessionLinkRequest(BaseModel):
    session_id: str


class RiskFlagsRequest(BaseModel):
    transcript: str


class MedicationsRequest(BaseModel):
    text: str
    source: Optional[str] = "transcript"  # "transcript" | "lab_report"


# In-memory appointment store: {id: appointment_dict}
_appointments: Dict[str, dict] = {}


def _check_login(username: str, password: str) -> bool:
    exp_user = os.getenv("APP_USERNAME", "admin")
    exp_pass = os.getenv("APP_PASSWORD", "change-me")
    user_ok = hmac.compare_digest(username or "", exp_user)
    pass_ok = hmac.compare_digest(password or "", exp_pass)
    return user_ok and pass_ok


def generate_qna_answer(question: str, transcript_id: str, use_cache: bool = True) -> Dict:
    """
    Generate QnA answer with guardrails, caching, and confidence threshold.
    
    Returns:
        Dict with answer, sources (with confidence), warnings, and cache_hit status
    """
    if rag is None:
        return {
            'answer': 'RAG module not available.',
            'sources': [],
            'warnings': ['RAG system not initialized.'],
            'cache_hit': False
        }
    
    # Create cache key from question + transcript_id
    cache_key = hashlib.md5(f"{question}:{transcript_id}".encode()).hexdigest()
    
    # Check cache if enabled
    if use_cache and cache_key in qna_cache:
        result = qna_cache[cache_key].copy()
        result['cache_hit'] = True
        return result
    
    try:
        # 1. Retrieve relevant chunks from ChromaDB
        chunks_with_scores = rag.query_chromadb(question, transcript_id, top_k=3)
        
        if not chunks_with_scores:
            return {
                'answer': "I couldn't find relevant information in the therapy session transcript. Please try asking a more specific question.",
                'sources': [],
                'warnings': ['No relevant chunks found in transcript.'],
                'cache_hit': False
            }
        
        # 2. Rerank retrieved chunks to improve precision (lightweight lexical reranker)
        warnings = []
        try:
            try:
                # Use reranker if available
                chunks_with_scores = rag.rerank_chunks(question, chunks_with_scores)
            except Exception:
                # If reranker isn't present or fails, fall back to original ordering
                pass

            best_confidence = chunks_with_scores[0][1] if chunks_with_scores else 0.0
            if best_confidence < rag.CONFIDENCE_THRESHOLD:
                warnings.append(f"⚠️ Low confidence ({best_confidence:.1%}): Answer may not be reliable. Verify with session content.")

            # 3. Build context prompt from (possibly reranked) chunks
            context_prompt, sources = rag.build_context_prompt(chunks_with_scores)
        except Exception as e:
            log.warning(f"Rerank/build context failed: {e}")
            context_prompt, sources = rag.build_context_prompt(chunks_with_scores)
        
        # 4. Prepare system prompt with guardrails
        system_prompt = """You are a healthcare AI assistant specialized in analyzing therapy session transcripts.

IMPORTANT GUARDRAILS:
1. Only answer questions based on the provided therapy session context.
2. Do NOT provide medical diagnoses or prescriptions.
3. Do NOT reveal or request personally identifiable information (PII).
4. If asked about information not in the session, clearly state: "This information is not mentioned in the session."
5. Be empathetic, concise, and professional.
6. Always cite which part of the session your answer comes from.

Remember: You are assisting licensed therapists, not replacing clinical judgment."""
        
        # 5. Call Azure OpenAI GPT to generate answer
        user_message = f"Based on this therapy session:\n\n{context_prompt}\n\nQuestion: {question}\n\nProvide a concise, evidence-based answer that cites the session."
        
        # Try Azure OpenAI SDK first, otherwise fall back to openai package, otherwise offline fallback
        answer = None
        try:
            # Prefer azure.ai.openai if available; import dynamically to avoid static import errors
            try:
                azure_openai_mod = importlib.import_module("azure.ai.openai")
                # Try to find a client class under common names used in different SDK versions
                AzureClientClass = getattr(azure_openai_mod, "AzureOpenAI", None) or getattr(azure_openai_mod, "OpenAI", None) or getattr(azure_openai_mod, "OpenAIClient", None)
                if AzureClientClass is None:
                    raise ImportError("Azure OpenAI client class not found in azure.ai.openai")

                client = AzureClientClass(
                    api_key=os.getenv("AZURE_OPENAI_KEY"),
                    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
                    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
                )
                deployment_name = os.getenv("AZURE_OPENAI_DEPLOYMENT_GPT", "gpt-4")

                # Try common calling patterns for different SDK variants
                try:
                    response = client.chat.completions.create(
                        model=deployment_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_message}
                        ],
                        temperature=0.7,
                        max_tokens=512,
                        top_p=0.95
                    )
                    # new-style response
                    answer = response.choices[0].message.content
                except Exception:
                    # alternative client method shape
                    resp = client.chat.create(
                        deployment_name=deployment_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_message}
                        ],
                        temperature=0.7,
                        max_tokens=512,
                        top_p=0.95
                    )
                    try:
                        answer = resp.choices[0].message.content
                    except Exception:
                        answer = resp.choices[0].text if getattr(resp, "choices", None) else ''

            except Exception:
                # Try the openai package (non-Azure) as a fallback
                import openai
                if os.getenv('OPENAI_API_KEY'):
                    openai.api_key = os.getenv('OPENAI_API_KEY')
                # If AZURE env vars are set but azure sdk not installed, try OpenAI-compatible API
                model_name = os.getenv('OPENAI_MODEL', 'gpt-4')
                resp = openai.ChatCompletion.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message}
                    ],
                    temperature=0.7,
                    max_tokens=512,
                    top_p=0.95
                )
                # openai.ChatCompletion returns choices[].message.content for new versions, fallback to choices[0].text
                try:
                    answer = resp.choices[0].message.content
                except Exception:
                    answer = resp.choices[0].text if resp.choices else ''

        except Exception as e:
            log.warning(f"OpenAI call failed; using offline fallback: {e}")
            # Offline fallback: extract key phrases from question and context
            answer = f"Based on the session context: {sources[0]['chunk'][:300]}... Please review the full session for complete details."
        
        # 6. Apply guardrails to check for hallucinations/PII
        raw_answer, guardrail_warnings = rag.apply_guardrails(question, answer)
        warnings.extend(guardrail_warnings)

        # 7. Post-process to create a paragraph-style answer from sources
        try:
            paragraph_answer = rag.stitch_paragraph_from_sources(sources)
            # Also strip timestamps/labels from the raw LLM answer if present
            try:
                cleaned_raw = rag.strip_timestamps_and_labels(raw_answer)
            except Exception:
                cleaned_raw = raw_answer

            # Prefer the cleaned raw answer when it is concise and meaningful; otherwise prefer the stitched paragraph
            if cleaned_raw and len(cleaned_raw) > 40 and not any(t in cleaned_raw for t in ['[00:', '[0', 'Therapist:', 'Client:']):
                final_answer = cleaned_raw
            else:
                final_answer = paragraph_answer or cleaned_raw or raw_answer
        except Exception:
            final_answer = raw_answer

        result = {
            'answer': final_answer,
            'raw_answer': raw_answer,
            'sources': sources,
            'warnings': warnings,
            'cache_hit': False
        }
        
        # Cache the result
        qna_cache[cache_key] = result.copy()
        result['cache_hit'] = False
        
        return result
    
    except Exception as e:
        log.exception("Error generating QnA answer")
        return {
            'answer': f'Error generating answer: {str(e)}',
            'sources': [],
            'warnings': [f'Backend error: {str(e)}'],
            'cache_hit': False
        }


# In-memory set of issued demo tokens (cleared on restart).
_issued_tokens = set()


def register_routes(app):
    @app.get('/health')
    def health():
        """Health check endpoint"""
        return {'status': 'healthy', 'available_endpoints': ['/api/login', '/api/summary', '/api/entities', '/api/soap', '/api/birp', '/api/transcribe', '/api/upload', '/api/ingest', '/api/qna', '/api/lab-report', '/api/appointments', '/api/appointments/match', '/api/appointments/{id}/link', '/api/note-assist', '/api/risk-flags', '/api/medications', '/ws/transcribe']}

    @app.post('/api/login')
    def api_login(req: LoginRequest):
        """Demo login: validate credentials from env and issue a session token."""
        if _check_login(req.username, req.password):
            token = secrets.token_hex(16)
            _issued_tokens.add(token)
            return {'token': token, 'username': req.username}
        raise HTTPException(status_code=401, detail='Invalid username or password')

    @app.post('/api/summary')
    def api_summary(req: SummaryRequest):
        try:
            result = ai_integration.generate_summary(req.transcript, summary_type=req.summary_type)
            return {'summary': result}
        except Exception as e:
            log.exception("Error in /api/summary")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/entities')
    def api_entities(req: EntitiesRequest):
        try:
            result = ai_integration.extract_key_entities(req.transcript)
            return {'entities': result}
        except Exception as e:
            log.exception("Error in /api/entities")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/soap')
    def api_soap(req: EntitiesRequest):
        try:
            result = ai_integration.summarize_soap(req.transcript)
            return {'soap': result}
        except Exception as e:
            log.exception("Error in /api/soap")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/birp')
    def api_birp(req: EntitiesRequest):
        try:
            result = ai_integration.summarize_birp(req.transcript)
            return {'birp': result}
        except Exception as e:
            log.exception("Error in /api/birp")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/lab-report')
    def api_lab_report(req: LabReportRequest):
        try:
            result = ai_integration.summarize_lab_report(req.report_text)
            return {'lab_report_summary': result}
        except Exception as e:
            log.exception("Error in /api/lab-report")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/qna')
    def api_qna(req: QnARequest):
        """QnA endpoint: retrieve relevant context and generate answer using Azure OpenAI"""
        try:
            result = generate_qna_answer(req.question, req.transcript_id, req.use_cache)
            return result
        except Exception as e:
            log.exception("Error in /api/qna")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/transcribe')
    def api_transcribe(file: UploadFile = File(...)):
        try:
            # Save uploaded file temporarily
            save_dir = os.path.join(os.getcwd(), 'uploads')
            os.makedirs(save_dir, exist_ok=True)
            dest = os.path.join(save_dir, file.filename)
            with open(dest, 'wb') as f:
                shutil.copyfileobj(file.file, f)
            
            # Call transcription function
            transcript = ai_integration.transcribe_audio(dest)
            
            # Embed and store transcript in ChromaDB for RAG
            transcript_id = None
            if rag and transcript:
                try:
                    transcript_id = rag.embed_and_store_transcript(transcript, transcript_id=None)
                    log.info(f"Stored transcript embeddings with id: {transcript_id}")
                except Exception as rag_error:
                    log.warning(f"Failed to embed transcript: {rag_error}")
            
            # Clean up temporary file
            try:
                os.remove(dest)
            except:
                pass
                
            return {'transcript': transcript, 'filename': file.filename, 'transcript_id': transcript_id}
        except Exception as e:
            log.exception("Error in /api/transcribe")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/upload')
    def api_upload(file: UploadFile = File(...)):
        try:
            save_dir = os.path.join(os.getcwd(), 'uploads')
            os.makedirs(save_dir, exist_ok=True)
            dest = os.path.join(save_dir, file.filename)
            with open(dest, 'wb') as f:
                shutil.copyfileobj(file.file, f)
            return {'filename': file.filename, 'path': dest}
        except Exception as e:
            log.exception("Error in /api/upload")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/ingest')
    def api_ingest(file: UploadFile = File(None), text: Optional[str] = None):
        """Ingest raw text or uploaded TXT/MD file directly into the RAG index (skips transcription).

        Accepts either a text file (.txt, .md) upload or a JSON/form field `text` containing the transcript.
        Returns a `transcript_id` that can be used by /api/qna.
        """
        try:
            content = None

            # If a file was uploaded, prefer that
            if file is not None:
                # read file bytes and decode
                raw = file.file.read()
                try:
                    content = raw.decode('utf-8')
                except Exception:
                    try:
                        content = raw.decode('latin-1')
                    except Exception:
                        content = None

            # If no file, check `text` field
            if not content and text:
                content = text

            if not content:
                raise HTTPException(status_code=400, detail='No text provided for ingest. Upload a .txt/.md file or provide `text`.')

            transcript_id = None
            if rag:
                try:
                    transcript_id = rag.embed_and_store_transcript(content, transcript_id=None)
                    log.info(f"Ingested content and stored transcript embeddings with id: {transcript_id}")
                except Exception as rag_error:
                    log.exception(f"Failed to embed ingested content: {rag_error}")
                    raise HTTPException(status_code=500, detail=f"Failed to embed content: {rag_error}")

            return {'transcript_id': transcript_id}
        except HTTPException:
            raise
        except Exception as e:
            log.exception("Error in /api/ingest")
            raise HTTPException(status_code=500, detail=str(e))

    # ── Appointment Scheduler endpoints ──────────────────────────────────

    @app.get('/api/appointments')
    def api_list_appointments():
        """Return all appointments sorted by date and time."""
        items = list(_appointments.values())
        items.sort(key=lambda a: (a['appointment_date'], a['appointment_time']))
        return {'appointments': items}

    @app.post('/api/appointments')
    def api_create_appointment(req: AppointmentCreate):
        """Create a new appointment."""
        try:
            appt_id = str(uuid.uuid4())
            now = datetime.utcnow().isoformat()
            appointment = {
                'id': appt_id,
                'patient_name': req.patient_name.strip(),
                'appointment_date': req.appointment_date,
                'appointment_time': req.appointment_time,
                'appointment_type': req.appointment_type,
                'notes': req.notes or '',
                'status': req.status or 'scheduled',
                'session_id': req.session_id,
                'created_at': now,
                'updated_at': now,
            }
            _appointments[appt_id] = appointment
            return appointment
        except Exception as e:
            log.exception("Error in POST /api/appointments")
            raise HTTPException(status_code=500, detail=str(e))

    @app.put('/api/appointments/{appt_id}')
    def api_update_appointment(appt_id: str, req: AppointmentUpdate):
        """Update an existing appointment."""
        if appt_id not in _appointments:
            raise HTTPException(status_code=404, detail='Appointment not found')
        appt = _appointments[appt_id]
        update_data = req.dict(exclude_none=True)
        appt.update(update_data)
        appt['updated_at'] = datetime.utcnow().isoformat()
        return appt

    @app.delete('/api/appointments/{appt_id}')
    def api_delete_appointment(appt_id: str):
        """Delete an appointment."""
        if appt_id not in _appointments:
            raise HTTPException(status_code=404, detail='Appointment not found')
        del _appointments[appt_id]
        return {'deleted': appt_id}

    @app.get('/api/appointments/match')
    def api_match_appointment(session_date: str):
        """Return scheduled appointments for a given date (exact match first, then ±1 day)."""
        from datetime import date as dt_date, timedelta
        candidates = [
            a for a in _appointments.values()
            if a['appointment_date'] == session_date and a['status'] == 'scheduled'
        ]
        if not candidates:
            try:
                d = dt_date.fromisoformat(session_date)
                window = {str(d - timedelta(days=1)), str(d + timedelta(days=1))}
                candidates = [
                    a for a in _appointments.values()
                    if a['appointment_date'] in window and a['status'] == 'scheduled'
                ]
            except ValueError:
                pass
        candidates.sort(key=lambda a: (a['appointment_date'], a['appointment_time']))
        return {'matches': candidates, 'match': candidates[0] if candidates else None}

    @app.post('/api/appointments/{appt_id}/link')
    def api_link_session(appt_id: str, req: SessionLinkRequest):
        """Link a transcript session to an appointment and mark it completed."""
        if appt_id not in _appointments:
            raise HTTPException(status_code=404, detail='Appointment not found')
        _appointments[appt_id]['session_id'] = req.session_id
        _appointments[appt_id]['status'] = 'completed'
        _appointments[appt_id]['updated_at'] = datetime.utcnow().isoformat()
        return _appointments[appt_id]

    @app.post('/api/note-assist')
    def api_note_assist(req: NoteAssistRequest):
        """Return a short AI continuation suggestion for a SOAP/BIRP note section."""
        try:
            system = (
                "You are a clinical documentation assistant. "
                "Continue the clinician's note for the given section. "
                "Return ONLY the continuation text (15-50 words). "
                "No headings, no bullet prefixes, no preamble. "
                "Be clinically precise and professional. Do not repeat what was already written."
            )
            context = req.transcript[:2000] if req.transcript else ''
            user_msg = (
                f"Transcript excerpt:\n{context}\n\n"
                f"Note type: {req.note_type.upper()}\n"
                f"Section: {req.section}\n"
                f"Text written so far:\n{req.current_text}\n\n"
                "Continue:"
            )
            suggestion = ai_integration._call_llm(system, user_msg, max_tokens=100)
            return {'suggestion': suggestion or 'No suggestion available — configure Azure OpenAI.'}
        except Exception as e:
            log.exception('Error in /api/note-assist')
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/risk-flags')
    def api_risk_flags(req: RiskFlagsRequest):
        """Detect clinical risk/crisis indicators in a transcript."""
        try:
            flags = ai_integration.detect_risk_flags(req.transcript)
            has_critical = any(f.get('severity') == 'critical' for f in flags)
            has_high = any(f.get('severity') == 'high' for f in flags)
            return {
                'flags': flags,
                'count': len(flags),
                'has_critical': has_critical,
                'has_high': has_high,
                'alert_level': 'critical' if has_critical else ('high' if has_high else ('moderate' if flags else 'none')),
            }
        except Exception as e:
            log.exception('Error in /api/risk-flags')
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/medications')
    def api_medications(req: MedicationsRequest):
        """Extract medication mentions from a transcript or lab report."""
        try:
            medications = ai_integration.extract_medications(req.text, source=req.source or 'transcript')
            return {
                'medications': medications,
                'count': len(medications),
            }
        except Exception as e:
            log.exception('Error in /api/medications')
            raise HTTPException(status_code=500, detail=str(e))

    @app.websocket('/ws/transcribe')
    async def ws_transcribe(websocket: WebSocket):
        """Real-time audio transcription: client streams raw PCM-16 (16 kHz mono) → Azure Speech → partial/final text back."""
        await websocket.accept()
        speechsdk_mod = getattr(ai_integration, 'speechsdk', None)
        speech_key = os.getenv('AZURE_SPEECH_KEY')
        speech_region = os.getenv('AZURE_SPEECH_REGION')

        if not speechsdk_mod or not speech_key or not speech_region:
            await websocket.send_json({
                'type': 'error',
                'text': 'Azure Speech not configured. Set AZURE_SPEECH_KEY and AZURE_SPEECH_REGION in your .env file.'
            })
            await websocket.close()
            return

        try:
            speech_config = speechsdk_mod.SpeechConfig(subscription=speech_key, region=speech_region)
            audio_format = speechsdk_mod.audio.AudioStreamFormat(
                samples_per_second=16000, bits_per_sample=16, channels=1
            )
            push_stream = speechsdk_mod.audio.PushAudioInputStream(audio_format)
            audio_config = speechsdk_mod.audio.AudioConfig(stream=push_stream)
            recognizer = speechsdk_mod.SpeechRecognizer(
                speech_config=speech_config, audio_config=audio_config
            )

            loop = asyncio.get_event_loop()

            def on_recognized(evt):
                if evt.result.text:
                    asyncio.run_coroutine_threadsafe(
                        websocket.send_json({'type': 'final', 'text': evt.result.text}), loop
                    )

            def on_recognizing(evt):
                if evt.result.text:
                    asyncio.run_coroutine_threadsafe(
                        websocket.send_json({'type': 'partial', 'text': evt.result.text}), loop
                    )

            recognizer.recognized.connect(on_recognized)
            recognizer.recognizing.connect(on_recognizing)
            recognizer.start_continuous_recognition_async().get()

            try:
                while True:
                    data = await websocket.receive_bytes()
                    push_stream.write(data)
            except WebSocketDisconnect:
                pass
            finally:
                recognizer.stop_continuous_recognition_async().get()
                push_stream.close()

        except Exception as e:
            log.exception('WebSocket transcription error')
            try:
                await websocket.send_json({'type': 'error', 'text': str(e)})
            except Exception:
                pass
