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

# Import database module for persistent users, appointments, and patient features
try:
    from backend import database as db
except ImportError:
    try:
        import database as db
    except ImportError:
        db = None
        log.warning("Database module not available")

# Import security module for JWT signing, verification, and brute-force protection
try:
    from backend import security
except ImportError:
    try:
        import security
    except ImportError:
        security = None
        log.warning("Security module not available")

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
    portal: Optional[str] = None  # "admin" | "therapist" | "client" | "patient"


class ForgotPasswordRequest(BaseModel):
    identifier: str


class ResetPasswordRequest(BaseModel):
    identifier: str
    code: str
    new_password: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    name: str
    role: Optional[str] = "therapist"  # "therapist" | "patient"
    email: Optional[str] = ""


class PatientCheckinRequest(BaseModel):
    username: str
    patient_name: str
    mood_score: int
    sleep_quality: Optional[str] = "good"
    stress_level: Optional[str] = "moderate"
    notes: Optional[str] = ""


class AppointmentCreate(BaseModel):
    patient_name: str
    patient_username: Optional[str] = None
    appointment_date: str          # ISO date string: YYYY-MM-DD
    appointment_time: str          # HH:MM (24-hour)
    appointment_type: str          # e.g. "Therapy Session"
    notes: Optional[str] = ""
    status: Optional[str] = "scheduled"   # scheduled | completed | cancelled | no-show
    session_id: Optional[str] = None


class AppointmentUpdate(BaseModel):
    patient_name: Optional[str] = None
    patient_username: Optional[str] = None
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


class PrescriptionCreate(BaseModel):
    username: str
    medication_name: str
    dosage: Optional[str] = "As directed"
    frequency: Optional[str] = "Once daily"
    instructions: Optional[str] = "Take as directed"
    prescribed_by: Optional[str] = "Clinical Staff"


class AutoAssignPrescriptionsRequest(BaseModel):
    transcript: str
    patient_username: str
    doctor_name: Optional[str] = "Dr. Alex Admin"


class PrescriptionUpdate(BaseModel):
    medication_name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    instructions: Optional[str] = None
    prescribed_by: Optional[str] = None


class ChatMessageCreate(BaseModel):
    sender_username: str
    sender_name: str
    sender_role: str  # 'therapist' | 'patient'
    recipient_username: str
    recipient_name: str
    patient_username: str
    message: str


class ChatReadRequest(BaseModel):
    patient_username: str
    reader_role: str  # 'therapist' | 'patient'


class TransactionCreate(BaseModel):
    patient_username: str
    patient_name: str
    doctor_name: Optional[str] = "Dr. Alex Admin"
    service_description: str
    amount: float
    currency: Optional[str] = "USD"
    payment_status: Optional[str] = "paid"
    payment_method: Optional[str] = "Credit Card"
    notes: Optional[str] = ""


class TransactionUpdate(BaseModel):
    payment_status: Optional[str] = None
    payment_method: Optional[str] = None
    notes: Optional[str] = None


def _check_login(username: str, password: str) -> Optional[dict]:
    # First check database
    if db and db.is_connected():
        user = db.authenticate_user(username, password)
        if user:
            return user

    # Fallback to .env APP_USERNAME / APP_PASSWORD (default role: therapist)
    exp_user = os.getenv("APP_USERNAME", "admin")
    exp_pass = os.getenv("APP_PASSWORD", "admin123")
    user_ok = hmac.compare_digest(username or "", exp_user)
    pass_ok = hmac.compare_digest(password or "", exp_pass)
    if user_ok and pass_ok:
        return {
            "id": "env-admin",
            "username": exp_user,
            "name": "Clinical Administrator",
            "role": "therapist",
            "email": "admin@clinic.com"
        }
    return None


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
                warnings.append(f"âš ï¸ Low confidence ({best_confidence:.1%}): Answer may not be reliable. Verify with session content.")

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


# In-memory dictionary of issued demo tokens -> user details
_issued_tokens = {}


def register_routes(app):
    @app.get('/health')
    def health():
        """Health check endpoint"""
        return {'status': 'healthy', 'available_endpoints': ['/api/login', '/api/register', '/api/summary', '/api/entities', '/api/soap', '/api/birp', '/api/transcribe', '/api/upload', '/api/ingest', '/api/qna', '/api/lab-report', '/api/appointments', '/api/appointments/match', '/api/appointments/{id}/link', '/api/note-assist', '/api/risk-flags', '/api/medications', '/api/patient/appointments', '/api/patient/checkins', '/api/patient/goals', '/api/patient/medications', '/api/therapist/checkins', '/ws/transcribe']}

    @app.post('/api/login')
    def api_login(req: LoginRequest):
        """Validate credentials, check lockout, verify portal role, and issue a cryptographic JWT."""
        # 1. Check brute-force lockout
        if security:
            security.check_account_lockout(req.username)

        # 2. Check credentials
        user = _check_login(req.username, req.password)
        if not user:
            attempts = security.record_failed_login(req.username) if security else 1
            if db and db.is_connected():
                db.log_security_event("LOGIN_FAILED", username=req.username, details=f"Failed password. Consecutive attempts: {attempts}")
            remaining = max(0, 5 - attempts)
            detail = "Invalid username or password."
            if remaining > 0 and remaining < 4:
                detail += f" ({remaining} attempts remaining before temporary lockout)"
            raise HTTPException(status_code=401, detail=detail)

        # 3. Enforce strict portal separation
        if req.portal in ["admin", "therapist"] and user.get("role") == "patient":
            if db and db.is_connected():
                db.log_security_event("UNAUTHORIZED_PORTAL_ATTEMPT", username=user["username"], role="patient", details="Patient tried to sign in to Admin/Clinical Portal")
            raise HTTPException(
                status_code=403,
                detail="Access Denied: This portal is restricted to authorized clinical staff and therapists. Please switch to the Client Portal."
            )
        if req.portal in ["patient", "client"] and user.get("role") == "therapist":
            if db and db.is_connected():
                db.log_security_event("UNAUTHORIZED_PORTAL_ATTEMPT", username=user["username"], role="therapist", details="Clinician tried to sign in to Client Portal")
            raise HTTPException(
                status_code=403,
                detail="Notice: Clinical staff must sign in via the Staff & Clinical Portal."
            )

        # 4. Successful login: reset lockout counter & log audit
        if security:
            security.reset_failed_login(req.username)
        if db and db.is_connected():
            db.log_security_event("LOGIN_SUCCESS", username=user["username"], role=user.get("role", "therapist"), details="Authorized sign-in")

        # 5. Create cryptographically signed JWT token (24h expiry)
        token_payload = {
            'sub': user.get('id', user['username']),
            'username': user['username'],
            'name': user.get('name', user['username']),
            'role': user.get('role', 'therapist')
        }
        token = security.create_jwt_token(token_payload) if security else secrets.token_hex(16)
        _issued_tokens[token] = user
        return {
            'token': token,
            'username': user['username'],
            'name': user.get('name', user['username']),
            'role': user.get('role', 'therapist')
        }

    @app.get('/api/security/audit-logs')
    def api_security_audit_logs():
        """Return security audit logs for administrators and clinical staff."""
        if not db:
            return {'logs': []}
        return {'logs': db.get_security_audit_logs(limit=50)}

    @app.get('/api/admin/patients')
    def api_admin_patients():
        """Return all registered patients with their clinical summaries for the Admin/Clinician Dashboard."""
        if not db:
            return {'patients': []}
        return {'patients': db.get_all_patients_summary()}


    @app.post('/api/auth/forgot-password')
    def api_forgot_password(req: ForgotPasswordRequest):
        """Initiate password recovery for a patient or clinical staff member."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')

        clean_ident = (req.identifier or '').strip()
        if not clean_ident:
            raise HTTPException(status_code=400, detail='Username or email is required')

        user = db.find_user_by_identifier(clean_ident)
        if not user:
            exp_user = os.getenv('APP_USERNAME', 'admin')
            if clean_ident.lower() == exp_user.lower():
                user = {
                    'username': exp_user,
                    'name': 'Clinical Administrator',
                    'role': 'therapist',
                    'email': 'admin@clinic.com'
                }

        if not user:
            raise HTTPException(
                status_code=404,
                detail='No registered account found matching that username or email address.'
            )

        import random
        code = f'{random.randint(100000, 999999)}'
        username = user['username']
        db.store_reset_code(username, code, expiry_minutes=15)

        raw_email = user.get('email') or ''
        if '@' in raw_email:
            parts = raw_email.split('@')
            p = parts[0]
            masked_p = p[0] + '***' + p[-1] if len(p) > 2 else '***'
            masked_email = f'{masked_p}@{parts[1]}'
        else:
            masked_email = 'your registered email'

        if db and db.is_connected():
            db.log_security_event(
                'PASSWORD_RESET_REQUESTED',
                username=username,
                role=user.get('role', 'patient'),
                details=f'Password reset verification code generated for {username}'
            )

        return {
            'success': True,
            'username': username,
            'masked_email': masked_email,
            'code': code,
            'message': f'Verification code sent to {masked_email}.'
        }

    @app.post('/api/auth/reset-password')
    def api_reset_password(req: ResetPasswordRequest):
        """Verify 6-digit recovery code and update user password."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')

        clean_ident = (req.identifier or '').strip()
        clean_code = (req.code or '').strip()
        new_pass = (req.new_password or '').strip()

        if not clean_ident or not clean_code or not new_pass:
            raise HTTPException(status_code=400, detail='Username/email, code, and new password are required')

        if len(new_pass) < 6:
            raise HTTPException(status_code=400, detail='New password must be at least 6 characters long')

        user = db.find_user_by_identifier(clean_ident)
        username = user['username'] if user else clean_ident.lower()

        valid = db.verify_and_clear_reset_code(username, clean_code)
        if not valid:
            raise HTTPException(status_code=400, detail='Invalid or expired verification code. Please request a new code.')

        success = db.reset_user_password(username, new_pass)
        if not success:
            raise HTTPException(status_code=500, detail='Failed to update password in database')

        if security:
            security.reset_failed_login(username)

        if db and db.is_connected():
            db.log_security_event(
                'PASSWORD_RESET_SUCCESS',
                username=username,
                role=user.get('role', 'patient') if user else 'user',
                details=f'Password successfully reset for {username}'
            )

        return {
            'success': True,
            'message': 'Password updated successfully! You can now sign in with your new password.'
        }

    @app.post('/api/register')
    def api_register(req: RegisterRequest):
        """Register a new patient account. Clinical staff and doctors cannot self-register."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not initialized")
        clean_user = (req.username or "").strip()
        clean_pass = (req.password or "").strip()
        clean_name = (req.name or "").strip()
        if not clean_user or not clean_pass or not clean_name:
            raise HTTPException(status_code=400, detail="Full name, username, and password are required")

        # Security Policy: Only patients can self-register. Doctors and clinical staff accounts MUST be provisioned by Clinic Administration.
        requested_role = (req.role or "").lower().strip()
        if requested_role in ["therapist", "admin", "doctor", "clinician", "provider"]:
            if db and db.is_connected():
                db.log_security_event("UNAUTHORIZED_REGISTRATION_ATTEMPT", username=clean_user, details="Attempted public registration as clinical staff/doctor")
            raise HTTPException(
                status_code=403,
                detail="Security Violation: Doctor and Clinical staff accounts cannot be self-registered publicly. Accounts must be provisioned by Clinic Administration."
            )

        try:
            # Force role to 'patient'
            user = db.create_user(
                username=clean_user,
                password=clean_pass,
                name=clean_name,
                role="patient",
                email=req.email or ""
            )
            if db and db.is_connected():
                db.log_security_event("REGISTRATION", username=clean_user, role="patient", details="Patient self-registered via Client Gateway")

            token_payload = {
                'sub': user['id'],
                'username': user['username'],
                'name': user['name'],
                'role': 'patient'
            }
            token = security.create_jwt_token(token_payload) if security else secrets.token_hex(16)
            _issued_tokens[token] = user
            return {
                'token': token,
                'username': user['username'],
                'name': user['name'],
                'role': 'patient'
            }
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        except Exception as e:
            log.exception("Registration error")
            raise HTTPException(status_code=500, detail="Failed to register user")

    @app.get('/api/me')
    def api_me(token: Optional[str] = None):
        """Return user profile for an active token."""
        if token and token in _issued_tokens:
            return _issued_tokens[token]
        return {'username': 'guest', 'role': 'guest'}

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

    @app.post('/api/combined-note')
    def api_combined_note(req: EntitiesRequest):
        """Generate a single unified note containing BOTH SOAP and BIRP clinical documentation."""
        try:
            result = ai_integration.summarize_combined_soap_birp(req.transcript)
            return {'combined_note': result}
        except Exception as e:
            log.exception("Error in /api/combined-note")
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

    # â”€â”€ Appointment Scheduler endpoints (persistent with database) â”€â”€â”€â”€â”€â”€â”€

    @app.get('/api/appointments/booked-slots')
    def api_get_booked_slots(date: str):
        """Return all active booked time slots for a date so users can see which are blocked."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not date:
            raise HTTPException(status_code=400, detail="Date parameter is required")
        booked = db.db_get_booked_slots(date)
        return {'date': date, 'booked_slots': booked}

    @app.get('/api/appointments')
    def api_list_appointments(patient_username: Optional[str] = None):
        """Return all appointments sorted by date and time (optionally filtered by patient)."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        return {'appointments': db.db_list_appointments(patient_username)}

    @app.post('/api/appointments')
    def api_create_appointment(req: AppointmentCreate):
        """Create a new appointment with slot collision protection."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        try:
            if not db.db_check_slot_available(req.appointment_date, req.appointment_time):
                raise HTTPException(
                    status_code=409,
                    detail=f"The time slot at {req.appointment_time} on {req.appointment_date} is already booked. Please choose an available slot."
                )

            appt_data = {
                'id': str(uuid.uuid4()),
                'patient_name': req.patient_name.strip(),
                'patient_username': req.patient_username,
                'appointment_date': req.appointment_date,
                'appointment_time': req.appointment_time,
                'appointment_type': req.appointment_type,
                'notes': req.notes or '',
                'status': req.status or 'scheduled',
                'session_id': req.session_id,
            }
            return db.db_create_appointment(appt_data)
        except HTTPException:
            raise
        except ValueError as ve:
            raise HTTPException(status_code=409, detail=str(ve))
        except Exception as e:
            log.exception("Error in POST /api/appointments")
            raise HTTPException(status_code=500, detail=str(e))

    @app.put('/api/appointments/{appt_id}')
    def api_update_appointment(appt_id: str, req: AppointmentUpdate):
        """Update an existing appointment with slot collision protection."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        try:
            update_data = req.dict(exclude_none=True)
            updated = db.db_update_appointment(appt_id, update_data)
            if not updated:
                raise HTTPException(status_code=404, detail='Appointment not found')
            return updated
        except ValueError as ve:
            raise HTTPException(status_code=409, detail=str(ve))

    @app.delete('/api/appointments/{appt_id}')
    def api_delete_appointment(appt_id: str):
        """Delete an appointment."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        success = db.db_delete_appointment(appt_id)
        if not success:
            raise HTTPException(status_code=404, detail='Appointment not found')
        return {'deleted': appt_id}

    @app.get('/api/appointments/match')
    def api_match_appointment(session_date: str):
        """Return scheduled appointments for a given date (exact match first, then ±1 day)."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        from datetime import date as dt_date, timedelta
        all_appts = db.db_list_appointments()
        candidates = [
            a for a in all_appts
            if a['appointment_date'] == session_date and a['status'] == 'scheduled'
        ]
        if not candidates:
            try:
                d = dt_date.fromisoformat(session_date)
                window = {str(d - timedelta(days=1)), str(d + timedelta(days=1))}
                candidates = [
                    a for a in all_appts
                    if a['appointment_date'] in window and a['status'] == 'scheduled'
                ]
            except ValueError:
                pass
        candidates.sort(key=lambda a: (a['appointment_date'], a['appointment_time']))
        return {'matches': candidates, 'match': candidates[0] if candidates else None}

    @app.post('/api/appointments/{appt_id}/link')
    def api_link_session(appt_id: str, req: SessionLinkRequest):
        """Link a transcript session to an appointment and mark it completed."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        updated = db.db_update_appointment(appt_id, {'session_id': req.session_id, 'status': 'completed'})
        if not updated:
            raise HTTPException(status_code=404, detail='Appointment not found')
        return updated

    # â”€â”€ Patient Portal endpoints â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    @app.get('/api/patient/appointments')
    def api_patient_appointments(username: str):
        """Get appointments specific to a patient."""
        if not db:
            return {'appointments': []}
        return {'appointments': db.db_list_appointments(patient_username=username)}

    @app.post('/api/patient/appointments')
    def api_patient_create_appointment(req: AppointmentCreate):
        """Patient requests or books a new therapy session with slot collision protection."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not db.db_check_slot_available(req.appointment_date, req.appointment_time):
            raise HTTPException(
                status_code=409,
                detail=f"The time slot at {req.appointment_time} on {req.appointment_date} is already booked by another patient. Please choose an available time slot."
            )
        data = {
            'patient_name': req.patient_name,
            'patient_username': req.patient_username,
            'appointment_date': req.appointment_date,
            'appointment_time': req.appointment_time,
            'appointment_type': req.appointment_type or "Therapy Session",
            'notes': req.notes or "Booked by patient via portal",
            'status': "scheduled"
        }
        try:
            return db.db_create_appointment(data)
        except ValueError as ve:
            raise HTTPException(status_code=409, detail=str(ve))

    @app.get('/api/patient/checkins')
    def api_get_patient_checkins(username: str):
        """Get check-in history for a patient."""
        if not db:
            return {'checkins': []}
        return {'checkins': db.get_patient_checkins(username=username)}

    @app.post('/api/patient/checkins')
    def api_submit_patient_checkin(req: PatientCheckinRequest):
        """Patient submits mood, sleep, stress check-in."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        return db.add_patient_checkin(
            username=req.username,
            patient_name=req.patient_name,
            mood_score=req.mood_score,
            sleep_quality=req.sleep_quality or "good",
            stress_level=req.stress_level or "moderate",
            notes=req.notes or ""
        )

    @app.get('/api/patient/goals')
    def api_get_patient_goals(username: str):
        """Get assigned homework and therapy action items."""
        if not db:
            return {'goals': []}
        return {'goals': db.get_patient_goals(username)}

    @app.post('/api/patient/goals/{goal_id}/toggle')
    def api_toggle_patient_goal(goal_id: str, username: str):
        """Toggle homework task completion."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        updated = db.toggle_patient_goal(goal_id, username)
        if not updated:
            raise HTTPException(status_code=404, detail="Goal not found")
        return updated

    @app.get('/api/patient/medications')
    def api_get_patient_medications(username: str):
        """Get prescribed medications and instructions for patient."""
        if not db:
            return {'medications': []}
        return {'medications': db.get_patient_medications(username)}

    # â”€â”€ Separate Patient Prescriptions assigned by Doctor â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    @app.get('/api/prescriptions')
    def api_get_prescriptions(username: Optional[str] = None):
        """Get prescriptions for a specific patient, or all prescriptions if clinician."""
        if not db:
            return {'prescriptions': []}
        if username:
            return {'prescriptions': db.get_patient_medications(username)}
        return {'prescriptions': db.get_all_patient_prescriptions()}

    @app.post('/api/prescriptions')
    def api_create_prescription(req: PrescriptionCreate):
        """Doctor assigns a new separate prescription to a specific patient."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not req.username or not req.medication_name:
            raise HTTPException(status_code=400, detail="Patient username and medication name are required")
        try:
            created = db.add_patient_medication(
                username=req.username,
                medication_name=req.medication_name,
                dosage=req.dosage or "As directed",
                frequency=req.frequency or "Once daily",
                instructions=req.instructions or "Take as directed",
                prescribed_by=req.prescribed_by or "Clinical Staff"
            )
            db.log_security_event("PRESCRIPTION_ASSIGNED", username=req.username, role="therapist", details=f"Assigned {req.medication_name} {req.dosage} by {req.prescribed_by}")
            return created
        except Exception as e:
            log.exception("Error in POST /api/prescriptions")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/prescriptions/auto-assign')
    def api_auto_assign_prescriptions(req: AutoAssignPrescriptionsRequest):
        """Automatically extracts all prescribed medications (e.g. Dolo 650, Vomikind-MD, etc.)
        from the spoken session dialogue and assigns them as active prescriptions to the patient in MongoDB.
        Avoids duplicate entries.
        """
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not req.patient_username:
            raise HTTPException(status_code=400, detail="patient_username is required")
        if not req.transcript.strip():
            return {'assigned': [], 'count': 0, 'all_detected': []}

        try:
            medications = ai_integration.extract_medications(req.transcript, source='transcript')
            assigned = []
            
            existing_meds = db.get_patient_medications(req.patient_username)
            existing_names = {m.get('medication_name', '').lower().strip() for m in existing_meds}

            for med in medications:
                med_name = med.get('name', '').strip()
                if not med_name:
                    continue

                is_dup = False
                for ex in existing_names:
                    if med_name.lower() in ex or ex in med_name.lower():
                        is_dup = True
                        break

                if not is_dup:
                    dosage = med.get('dosage') or "As directed"
                    frequency = med.get('frequency') or "When needed / PRN"
                    instructions = med.get('context') or "Spoken by doctor during voice consultation session."
                    if len(instructions) > 160:
                        instructions = instructions[:157] + "..."
                    doctor = req.doctor_name or "Dr. Alex Admin"

                    created = db.add_patient_medication(
                        username=req.patient_username,
                        medication_name=med_name,
                        dosage=dosage,
                        frequency=frequency,
                        instructions=instructions,
                        prescribed_by=doctor
                    )
                    assigned.append(created)
                    existing_names.add(med_name.lower())
                    
                    db.log_security_event(
                        "AUTO_PRESCRIPTION_ASSIGNED",
                        username=req.patient_username,
                        role="therapist",
                        details=f"Auto-prescribed {med_name} ({dosage}, {frequency}) from voice dialogue."
                    )

            return {
                'assigned': assigned,
                'count': len(assigned),
                'all_detected': medications
            }
        except Exception as e:
            log.exception("Error in /api/prescriptions/auto-assign")
            raise HTTPException(status_code=500, detail=str(e))

    @app.put('/api/prescriptions/{med_id}')
    def api_update_prescription(med_id: str, req: PrescriptionUpdate):
        """Doctor updates dosage, frequency/time to consume, or instructions for a prescription."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        payload = {k: v for k, v in req.dict(exclude_none=True).items() if v is not None}
        updated = db.update_patient_medication(med_id, payload)
        if not updated:
            raise HTTPException(status_code=404, detail="Prescription not found")
        db.log_security_event("PRESCRIPTION_UPDATED", username=updated.get("username", "patient"), role="therapist", details=f"Updated medication {updated.get('medication_name')}: dosage={updated.get('dosage')}, freq={updated.get('frequency')}")
        return updated

    @app.delete('/api/prescriptions/{med_id}')
    def api_delete_prescription(med_id: str):
        """Doctor discontinues/removes a prescription."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        success = db.delete_patient_medication(med_id)
        if not success:
            raise HTTPException(status_code=404, detail="Prescription not found")
        return {'deleted': med_id}

    # â”€â”€ Doctor-Patient 1-on-1 Direct Messaging / Chat â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    @app.get('/api/chat/threads')
    def api_get_chat_threads(role: Optional[str] = None, username: Optional[str] = None):
        """Get all conversation threads. Clinician sees all patients; Patient sees care team doctors."""
        if not db:
            return {'threads': []}
        if role == 'patient' and username:
            return {'threads': db.get_patient_chat_threads(username)}
        return {'threads': db.get_doctor_chat_threads(username)}

    @app.get('/api/chat/messages')
    def api_get_chat_messages(patient_username: str, doctor_username: Optional[str] = None):
        """Get message history for a 1-on-1 thread between doctor and patient."""
        if not db:
            return {'messages': []}
        if not patient_username:
            raise HTTPException(status_code=400, detail="patient_username is required")
        return {'messages': db.get_conversation_messages(patient_username, doctor_username)}

    @app.post('/api/chat/message')
    def api_send_chat_message(req: ChatMessageCreate):
        """Send a direct message between doctor and an individual patient."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not req.message.strip():
            raise HTTPException(status_code=400, detail="Message content cannot be empty")
        try:
            msg = db.send_direct_message(
                sender_username=req.sender_username,
                sender_name=req.sender_name,
                sender_role=req.sender_role,
                recipient_username=req.recipient_username,
                recipient_name=req.recipient_name,
                patient_username=req.patient_username,
                message=req.message
            )
            return msg
        except Exception as e:
            log.exception("Error in POST /api/chat/messages")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/chat/read')
    def api_mark_chat_read(req: ChatReadRequest):
        """Mark conversation messages as read."""
        if not db:
            return {'marked_read': 0}
        count = db.mark_messages_read(req.patient_username, req.reader_role)
        return {'marked_read': count}

    @app.get('/api/therapist/checkins')
    def api_therapist_checkins():
        """Clinician endpoint to review all recent patient check-ins."""
        if not db:
            return {'checkins': []}
        return {'checkins': db.get_patient_checkins()}

    # â”€â”€ Billing Transactions & Receipts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    @app.get('/api/transactions')
    def api_get_transactions(patient_username: Optional[str] = None):
        """List billing transactions. If patient_username provided, filter to that patient."""
        if not db:
            return {'transactions': []}
        return {'transactions': db.get_transactions(patient_username)}

    @app.get('/api/transactions/{tx_id}')
    def api_get_transaction(tx_id: str):
        """Get single transaction receipt details."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        tx = db.get_transaction_by_id(tx_id)
        if not tx:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return tx

    @app.post('/api/transactions')
    def api_create_transaction(req: TransactionCreate):
        """Doctor/Clinic generates a new invoice or billing charge."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        try:
            tx = db.create_transaction(req.dict())
            db.log_security_event("BILLING_INVOICE_CREATED", username=req.patient_username, role="therapist", details=f"Created invoice {tx.get('invoice_number')} for {req.service_description}: ${req.amount}")
            return tx
        except Exception as e:
            log.exception("Error in POST /api/transactions")
            raise HTTPException(status_code=500, detail=str(e))

    @app.put('/api/transactions/{tx_id}')
    def api_update_transaction(tx_id: str, req: TransactionUpdate):
        """Update transaction payment status (e.g. mark as paid, change method)."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        updated = db.update_transaction_status(
            tx_id, 
            payment_status=req.payment_status or "paid", 
            payment_method=req.payment_method
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return updated

    @app.delete('/api/transactions/{tx_id}')
    def api_delete_transaction(tx_id: str):
        """Delete / void a transaction."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        success = db.delete_transaction(tx_id)
        if not success:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return {'deleted': tx_id}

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
            if not suggestion and req.transcript:
                # Use local trained ML model to provide section-specific continuation
                try:
                    from ml.inference import MLClinicalSummarizer
                    summarizer = MLClinicalSummarizer()
                    if summarizer.is_ready():
                        res = summarizer.summarize_to_soap(req.transcript)
                        sec_key = req.section.lower().strip()
                        if "subj" in sec_key or "behavior" in sec_key:
                            suggestion = res.get("subjective", "").replace("- ", "").replace("\n", " ")
                        elif "obj" in sec_key:
                            suggestion = res.get("objective", "").replace("- ", "").replace("\n", " ")
                        elif "assess" in sec_key or "response" in sec_key:
                            suggestion = res.get("assessment", "").replace("- ", "").replace("\n", " ")
                        elif "plan" in sec_key:
                            suggestion = res.get("plan", "").replace("- ", "").replace("\n", " ")
                except Exception as ml_err:
                    log.warning(f"ML Note Assist fallback error: {ml_err}")

            return {'suggestion': suggestion or 'Document relevant session findings, clinical observations, and follow-up interventions.'}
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
        """Real-time audio transcription: client streams raw PCM-16 (16 kHz mono) â†’ Azure Speech â†’ partial/final text back."""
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







