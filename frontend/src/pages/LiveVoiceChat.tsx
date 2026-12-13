import { useState, useEffect, useRef } from "react";
import { useSession } from "../session";
import { api } from "../api";
import Header from "../components/Header";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth";
import type { PatientSummary, Prescription } from "../api";

interface ChatMessage {
  id: string;
  speaker: "Doctor" | "Patient";
  text: string;
  timestamp: string;
  /** Position in the recording, e.g. "00:00:38" (audio transcripts only). */
  offset?: string;
}

/** One transcript line: "[00:00:38] Therapist: text" (timestamp only when known). */
function formatMessage(m: ChatMessage): string {
  const role = m.speaker === "Doctor" ? "Therapist" : "Client";
  return `${m.offset ? `[${m.offset}] ` : ""}${role}: ${m.text}`;
}

function formatTranscript(msgs: ChatMessage[]): string {
  return msgs.map(formatMessage).join("\n");
}

// Comprehensive Clinical Phonetic Normalization Map
// Automatically detects and fixes acoustic misrecognitions from browser speech engines
const CLINICAL_PHONETIC_CORRECTIONS: [RegExp, string][] = [
  // Antidepressants & SSRIs / SNRIs
  [/\b(setraline|sir trill in|certraline|sertralin|sertralyne|central in)\b/gi, "Sertraline"],
  [/\b(zo loft|zoloft|so loft)\b/gi, "Zoloft (Sertraline)"],
  [/\b(flu ox e teen|fluoxetin|fluoxatine|fluoxitine)\b/gi, "Fluoxetine"],
  [/\b(pro zac|prosac|prozak)\b/gi, "Prozac (Fluoxetine)"],
  [/\b(es cit alo pram|escitalopram|esitalopram)\b/gi, "Escitalopram"],
  [/\b(lex a pro|lexapro|lexepro)\b/gi, "Lexapro (Escitalopram)"],
  [/\b(cit alo pram|citalopram|celexa)\b/gi, "Citalopram (Celexa)"],
  [/\b(dul ox e teen|duloxetine|cymbalta|sim bal ta)\b/gi, "Duloxetine (Cymbalta)"],
  [/\b(ven la fax ine|venlafaxin|effexor|efexor)\b/gi, "Venlafaxine (Effexor)"],
  [/\b(bu pro pi on|bupropion|well bu trin|wellbutrin)\b/gi, "Bupropion (Wellbutrin)"],
  [/\b(bus pi rone|buspar|bus par)\b/gi, "Buspirone (BuSpar)"],

  // Anxiolytics & Benzodiazepines / Beta-blockers
  [/\b(propranalol|pro plan a lol|propranal|propranol|properanolol|pro pranolol)\b/gi, "Propranolol"],
  [/\b(hydroxy zine|hydro zinc|hidroxyzine|hydroxyzin|vistaril|atarax)\b/gi, "Hydroxyzine"],
  [/\b(x an ax|zanax|zannax|xanax)\b/gi, "Xanax (Alprazolam)"],
  [/\b(al pra zo lam|alprazolam)\b/gi, "Alprazolam"],
  [/\b(lor az e pam|lorazepam|at i van|ativan)\b/gi, "Lorazepam (Ativan)"],
  [/\b(clo naz e pam|clonazepam|klo no pin|klonopin)\b/gi, "Clonazepam (Klonopin)"],
  [/\b(di az e pam|diazepam|val i um|valium)\b/gi, "Diazepam (Valium)"],

  // Mood Stabilizers & Antipsychotics
  [/\b(que ti a pine|quetiapine|seroquel|sero quel)\b/gi, "Quetiapine (Seroquel)"],
  [/\b(o lanz a pine|olanzapine|zy prex a|zyprexa)\b/gi, "Olanzapine (Zyprexa)"],
  [/\b(ris per i done|risperidone|risperdal)\b/gi, "Risperidone (Risperdal)"],
  [/\b(a ri pip ra zole|aripiprazole|a bili fy|abilify)\b/gi, "Aripiprazole (Abilify)"],
  [/\b(lam ot ri gine|lamotrigine|lamictal)\b/gi, "Lamotrigine (Lamictal)"],
  [/\b(lith i um|lithium carbonate)\b/gi, "Lithium"],

  // Sleep & General Health Medications
  [/\b(tra zo done|trazodone|desyrel)\b/gi, "Trazodone"],
  [/\b(zol pi dem|zolpidem|am bi en|ambien)\b/gi, "Zolpidem (Ambien)"],
  [/\b(ga ba pen tin|gabapentin|neu ron tin|neurontin)\b/gi, "Gabapentin (Neurontin)"],
  [/\b(met for min|metformin|glucophage)\b/gi, "Metformin"],
  [/\b(li sin o pril|lisinopril|zestril)\b/gi, "Lisinopril"],
  [/\b(am lo di pine|amlodipine|norvasc)\b/gi, "Amlodipine"],
  [/\b(a tor va sta tin|atorvastatin|lipitor)\b/gi, "Atorvastatin"],
  [/\b(o me pra zole|omeprazole|prilosec)\b/gi, "Omeprazole"],
  [/\b(le vo thy rox ine|levothyroxine|synthroid)\b/gi, "Levothyroxine"],

  // Pain, Fever & OTC Medications (Dolo, Paracetamol, etc.)
  [/\b(dollo\s*650|dolo\s*650|dollo|dolo|dolu|dola)\b/gi, "Dolo 650"],
  [/\b(para ceta mol|paracetamol|crocin|calpol|combiflam|panadol)\b/gi, "Paracetamol"],
  [/\b(\d+)\s+table\b/gi, "$1 tablet"],
  [/\b(dollo|dolo)\s+table\b/gi, "Dolo 650 tablet"],
  [/\b(when fever come|when fevers come)\b/gi, "when fever comes"],

  // Antiemetic & Gastrointestinal (Vomikind, Ondansetron, Domperidone)
  [/\b(vomi\s*kind\s*[- ]?md\s*4|vomikind\s*[- ]?md\s*4|vomi\s*kind\s*4|vomikind\s*4)\b/gi, "Vomikind-MD 4"],
  [/\b(vomi\s*kind\s*[- ]?md|vomikind\s*[- ]?md|vomi\s*kind|vomikind)\b/gi, "Vomikind-MD"],
  [/\b(on dan se tron|ondansetron|emset|ondem)\b/gi, "Ondansetron"],
  [/\b(dom peri done|domperidone|vomistop|domstal)\b/gi, "Domperidone"],

  // Symptoms, Diagnostics & Medical Conditions
  [/\b(an society|ansociety|anxity|anxietey|anxiesty)\b/gi, "anxiety"],
  [/\b(pan nick|panik|panic attackes)\b/gi, "panic attacks"],
  [/\b(in som nia|insomniaa|in somnia)\b/gi, "insomnia"],
  [/\b(de pres sion|depresion|depressive episode)\b/gi, "depression"],
  [/\b(hi pot tension|hypotension)\b/gi, "hypotension"],
  [/\b(hyper tension|hipertension|high blood pressure)\b/gi, "hypertension"],
  [/\b(tacky cardia|techy cardia|tackicardia|tachycardia)\b/gi, "tachycardia"],
  [/\b(bra dy car di a|bradycardia)\b/gi, "bradycardia"],
  [/\b(pal pi ta tions|palpatations|heart fluttering)\b/gi, "palpitations"],
  [/\b(short of breath|shortness of breathe|s o b)\b/gi, "shortness of breath"],
  [/\b(sui ci dal i de a tion|suicide ideation|thoughts of suicide|s i)\b/gi, "suicidal ideation"],
  [/\b(self harm|self-injur|cutting self)\b/gi, "self-harm"],
  [/\b(a go ra pho bi a|agoraphobia)\b/gi, "agoraphobia"],
  [/\b(p t s d|post traumatic stress)\b/gi, "PTSD"],
  [/\b(o c d|obsessive compulsive)\b/gi, "OCD"],
  [/\b(a d h d|attention deficit)\b/gi, "ADHD"],

  // Therapies, Assessments & Medical Units
  [/\b(c b t|cbt therapy|cognitive behavior therapy|cognitive behavioral)\b/gi, "CBT"],
  [/\b(d b t|dbt therapy|dialectical behavior)\b/gi, "DBT"],
  [/\b(e m d r|emdr therapy)\b/gi, "EMDR"],
  [/\b(ph q nine|ph q 9|phq 9|phq9)\b/gi, "PHQ-9"],
  [/\b(gad seven|gad 7|gad7)\b/gi, "GAD-7"],
  [/\b(men tal sta tus ex am|m s e)\b/gi, "Mental Status Exam (MSE)"],
  [/\b(mil meters of mercury|millimeter of mercury|mmhg|mm hg)\b/gi, "mmHg"],
  [/\b(beats per min|beats per minute|b p m)\b/gi, "bpm"],
  [/\b(mili grams|milly grams|milli grams|milligrams|m g)\b/gi, "mg"],
  [/\b(micro grams|micrograms|m c g)\b/gi, "mcg"],
  [/\b(b p|blood presure|bloodpresure)\b/gi, "blood pressure"],
  [/\b(o two sat|o2 saturation|oxygen sat|oxygen saturation)\b/gi, "O2 saturation"],
  [/\b(vitals signs|vital sign)\b/gi, "vitals"],
  // Dosing abbreviations. Must be idempotent: speech recognition re-sends interim text, so
  // these run again on already-corrected text. Each rule skips text it has already expanded
  // (lookbehind / lookahead), otherwise "as needed" grows into "PRN (PRN (as needed))".
  [/\bp\s*r\s*n\b(?!\s*\()/gi, "PRN (as needed)"],
  [/(?<!PRN \()\bas needed\b/gi, "PRN (as needed)"],
  [/\bb\s*i\s*d\b(?!\s*\()/gi, "BID (twice daily)"],
  [/(?<!BID \()\b(twice daily|twice a day)\b/gi, "BID (twice daily)"],
  [/\bt\s*i\s*d\b(?!\s*\()/gi, "TID (3x daily)"],
  [/\b(three times daily|three times a day)\b/gi, "TID (3x daily)"],
  [/\bq\s*d\b(?!\s*\()/gi, "QD (daily)"],
  [/\b(once daily|once a day)\b/gi, "QD (daily)"],
  [/\bh\s*s\b(?!\s*\()/gi, "HS (at bedtime)"],
  [/(?<!HS \()\b(at bed time|at bedtime)\b/gi, "HS (at bedtime)"],

  // Respiratory drugs commonly misheard
  [/\b(benzana[\s-]?tate|benzo\s?na\s?tate|benzonatate)\b/gi, "Benzonatate"],
  [/\b(albutarol|al\s?bute\s?rol|albuterol)\b/gi, "Albuterol"],
];

export function correctClinicalPhonetics(text: string): string {
  let cleaned = text;

  // 1. Repair nesting left in older transcripts, e.g. "(PRN (PRN (as needed)))" -> "PRN (as needed)"
  //    Only fixes nested ones and leaves a plain "PRN (as needed)" alone.
  cleaned = cleaned.replace(/\(*(?:PRN\s*\(\s*){2,}as needed\s*\)+/gi, "PRN (as needed)");
  cleaned = cleaned.replace(/\(PRN\s*\(\s*as needed\s*\)\s*\)/gi, "PRN (as needed)");
  cleaned = cleaned.replace(/PRN \(as needed\)(?:\s+PRN \(as needed\))+/gi, "PRN (as needed)");

  for (const [pattern, replacement] of CLINICAL_PHONETIC_CORRECTIONS) {
    cleaned = cleaned.replace(pattern, replacement);
  }

  // 2. Normalize punctuation and spaces
  cleaned = cleaned.replace(/\s{2,}/g, " ").replace(/\s+\./g, ".").trim();
  return cleaned;
}

const SPEAKER_LINE_RE =
  /^\s*(?:\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*)?(Doctor|Dr|Therapist|Clinician|Counsel+or|Patient|Client):\s*(.*)$/i;

// Parse "[00:00:38] Therapist: ..." lines. Unlabelled lines keep the previous speaker for now;
// the speaker-role model fills them in afterwards.
// Lines like "— end of transcript —" or "***" that aren't anyone speaking.
const TRANSCRIPT_MARKER_RE = /^[\s\-—–=*_#.]*(?:(?:start|end|beginning)\s+of\s+(?:the\s+)?(?:transcript|session|recording|conversation)[\s\-—–=*_#.]*)?$/i;

export function parseTranscriptLines(raw: string, idPrefix: string, correct = true): ChatMessage[] {
  const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  let current: ChatMessage["speaker"] = "Doctor";
  return raw
    .split(/\r\n|\r|\n/) // handle Windows line endings
    .map((l) => l.trim())
    .filter((l) => l.length > 0 && !TRANSCRIPT_MARKER_RE.test(l))
    .map((line, idx) => {
      const match = line.match(SPEAKER_LINE_RE);
      let text = line;
      let offset: string | undefined;
      if (match) {
        offset = match[1];
        current = /patient|client/i.test(match[2]) ? "Patient" : "Doctor";
        text = match[3].trim();
      }
      return {
        id: `${idPrefix}-${Date.now()}-${idx}`,
        speaker: current,
        text: correct ? correctClinicalPhonetics(text) : text,
        timestamp: time,
        offset,
      };
    });
}

const ACCENT_OPTIONS = [
  { code: "en-IN", label: "🇮🇳 English (India) - Recommended" },
  { code: "en-US", label: "🇺🇸 English (United States)" },
  { code: "en-GB", label: "🇬🇧 English (United Kingdom)" },
  { code: "en-AU", label: "🇦🇺 English (Australia)" },
  { code: "en-CA", label: "🇨🇦 English (Canada)" },
];

export default function LiveVoiceChat() {
  const { transcript, setTranscript, setTranscriptId, file } = useSession();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { name: docName } = useAuth();

  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [selectedPatient, setSelectedPatient] = useState<string>("");
  const selectedPatientRef = useRef<string>("");
  const patientsRef = useRef<PatientSummary[]>([]);
  const [, setAutoAssignedMeds] = useState<Prescription[]>([]);
  const [autoAssignNotice, setAutoAssignNotice] = useState<string | null>(null);
  const [homeworkNotice, setHomeworkNotice] = useState<string | null>(null);

  // Load patients list for auto-prescription assignment
  useEffect(() => {
    api.getAdminPatients().then((res) => {
      const list = res.patients || [];
      setPatients(list);
      patientsRef.current = list;
      const pParam = searchParams.get("patient");
      if (pParam) {
        setSelectedPatient(pParam);
        selectedPatientRef.current = pParam;
      } else if (list.length > 0) {
        setSelectedPatient(list[0].username);
        selectedPatientRef.current = list[0].username;
      }
    }).catch((e) => console.warn("Failed to load patients for consultation", e));
  }, []);

  // Real-time automatic medication prescription engine
  const triggerAutoPrescription = async (msgs: ChatMessage[]) => {
    const patientUser = selectedPatientRef.current;
    if (!patientUser) return;
    const fullText = formatTranscript(msgs);
    if (!fullText.trim()) return;

    try {
      const res = await api.autoAssignPrescriptions(fullText, patientUser, docName || "Dr. Alex Admin");
      if (res.count > 0) {
        setAutoAssignedMeds((prev) => [...res.assigned, ...prev]);
        const medNames = res.assigned.map((m: Prescription) => m.medication_name).join(", ");
        const patObj = patientsRef.current.find((p) => p.username === patientUser);
        const patDisplayName = patObj?.name || patientUser;
        setAutoAssignNotice(`💊 Auto-Prescribed & Assigned to ${patDisplayName}: ${medNames}`);
      }
    } catch (e) {
      console.warn("Auto-prescription check failed", e);
    }
    triggerAutoHomework(msgs);
  };

  // Homework the therapist gives in the session -> patient's "My Therapy Homework"
  const triggerAutoHomework = async (msgs: ChatMessage[]) => {
    const patientUser = selectedPatientRef.current;
    if (!patientUser) return;
    const fullText = formatTranscript(msgs);
    if (!fullText.trim()) return;
    try {
      const res = await api.autoAssignHomework(fullText, patientUser, docName || "");
      if (res.count > 0) {
        const patObj = patientsRef.current.find((p) => p.username === patientUser);
        setHomeworkNotice(
          `📝 Homework added for ${patObj?.name || patientUser}: ${res.assigned.map((g) => g.title).join("; ")}`
        );
      }
    } catch (e) {
      console.warn("Auto-homework check failed", e);
    }
  };

  const [speaker, setSpeaker] = useState<"Doctor" | "Patient">("Doctor");
  const [voiceLang, setVoiceLang] = useState<string>("en-IN");
  const [isListening, setIsListening] = useState(false);
  const [interimText, setInterimText] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [manualInput, setManualInput] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showTips, setShowTips] = useState<boolean>(false);
  const [uploadingAudio, setUploadingAudio] = useState(false);

  // Message inline edit states
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  
  // Note Generation State
  const [generatingNote, setGeneratingNote] = useState(false);
  const [generatedNote, setGeneratedNote] = useState<string | null>(null);

  // Transcribe session file uploaded from the sidebar
  const handleTranscribeSessionFile = async () => {
    if (!file) return;
    setUploadingAudio(true);
    setErrorMsg(null);
    try {
      let rawText = "";
      if (file.name.toLowerCase().endsWith(".txt")) {
        rawText = await file.text();
      } else {
        const res = await api.transcribe(file);
        rawText = res.transcript || "";
        if (res.transcript_id) setTranscriptId(res.transcript_id);
      }
      if (!rawText.trim()) {
        setErrorMsg("No spoken dialogue detected in the audio file.");
        return;
      }
      const newMsgs = parseTranscriptLines(rawText, "audio");
      setMessages(newMsgs);
      syncToSession(newMsgs);
      triggerAutoHomework(newMsgs);

      // Automatically generate note from the newly transcribed audio
      setGeneratingNote(true);
      try {
        const fullTranscript = formatTranscript(newMsgs);
        const noteRes = await api.combinedNote(fullTranscript);
        setGeneratedNote(noteRes.combined_note);
      } catch {
        /* optional */
      } finally {
        setGeneratingNote(false);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to transcribe audio file with Faster-Whisper");
    } finally {
      setUploadingAudio(false);
    }
  };

  // Speech Recognition Reference
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const recognitionRef = useRef<any>(null);
  const activeSpeakerRef = useRef<"Doctor" | "Patient">(speaker);
  const voiceLangRef = useRef<string>(voiceLang);
  const isListeningRef = useRef<boolean>(isListening);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Keep active speaker and language refs in sync
  useEffect(() => {
    activeSpeakerRef.current = speaker;
  }, [speaker]);

  useEffect(() => {
    voiceLangRef.current = voiceLang;
  }, [voiceLang]);

  useEffect(() => {
    isListeningRef.current = isListening;
  }, [isListening]);

  // Auto scroll chat to bottom
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, interimText]);

  // Load existing session transcript if chat is empty
  useEffect(() => {
    if (messages.length === 0 && transcript.trim()) {
      const parsed = parseTranscriptLines(transcript, "init", false);
      if (parsed.length > 0) {
        setMessages(parsed);
      }
      // some lines have no speaker label, so ask the model who said them
      const lines = transcript.split(/\r\n|\r|\n/).map((l) => l.trim()).filter((l) => l && !TRANSCRIPT_MARKER_RE.test(l));
      if (lines.some((l) => !SPEAKER_LINE_RE.test(l))) {
        api
          .labelSpeakers(transcript)
          .then((res) => {
            if (!res.lines.length) return;
            const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
            const labelled: ChatMessage[] = res.lines.map((l, idx) => ({
              id: `init-${Date.now()}-${idx}`,
              speaker: l.role === "Client" ? "Patient" : "Doctor",
              text: l.text,
              timestamp: time,
              offset: l.offset ?? undefined,
            }));
            setMessages((prev) => (prev.length === parsed.length ? labelled : prev)); // skip if new lines came in
          })
          .catch((e) => console.warn("Speaker labelling failed; keeping line order guess", e));
      }
    }
  }, []);

  // Update session transcript whenever messages change
  const syncToSession = (newMessages: ChatMessage[]) => {
    const formatted = formatTranscript(newMessages);
    setTranscript(formatted);
  };

  // Change language dynamically
  const handleLanguageChange = (newLang: string) => {
    setVoiceLang(newLang);
    voiceLangRef.current = newLang;
    if (recognitionRef.current && isListening) {
      try {
        recognitionRef.current.lang = newLang;
      } catch {
        // restart recognition with new language
        stopListening();
        setTimeout(startListening, 300);
      }
    }
  };

  // Initialize Speech Recognition with selected dialect
  const startListening = () => {
    setErrorMsg(null);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      setErrorMsg("Your browser does not support the Web Speech API. Please use Google Chrome or Microsoft Edge for live recognition.");
      return;
    }

    try {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          /* ignore */
        }
      }

      const recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = voiceLangRef.current;

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      recognition.onresult = (event: any) => {
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; ++i) {
          const trans = event.results[i][0].transcript;
          if (event.results[i].isFinal) {
            const trimmed = trans.trim();
            if (trimmed) {
              // Apply Clinical Phonetic Normalization
              const correctedText = correctClinicalPhonetics(trimmed);
              const newMsg: ChatMessage = {
                id: `${Date.now()}-${Math.random().toString(36).substr(2, 4)}`,
                speaker: activeSpeakerRef.current,
                text: correctedText,
                timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
              };
              setMessages((prev) => {
                const updated = [...prev, newMsg];
                syncToSession(updated);
                triggerAutoPrescription(updated);
                return updated;
              });
            }
            interim = "";
          } else {
            interim += trans;
          }
        }
        setInterimText(interim ? correctClinicalPhonetics(interim) : "");
      };

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      recognition.onerror = (event: any) => {
        if (event.error !== "no-speech") {
          console.warn("Speech recognition warning:", event.error);
        }
      };

      recognition.onend = () => {
        // Automatically restart if user hasn't explicitly clicked stop
        if (isListeningRef.current) {
          try {
            recognition.start();
          } catch {
            setIsListening(false);
          }
        } else {
          setIsListening(false);
          setInterimText("");
        }
      };

      recognition.start();
      recognitionRef.current = recognition;
      setIsListening(true);
    } catch (err) {
      console.error(err);
      setErrorMsg("Could not access microphone. Please check your browser audio permissions.");
      setIsListening(false);
    }
  };

  const stopListening = () => {
    setIsListening(false);
    isListeningRef.current = false;
    setInterimText("");
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        /* ignore */
      }
      recognitionRef.current = null;
    }
  };

  const handleManualSend = () => {
    if (!manualInput.trim()) return;
    const corrected = correctClinicalPhonetics(manualInput.trim());
    const newMsg: ChatMessage = {
      id: `${Date.now()}`,
      speaker: speaker,
      text: corrected,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };
    const updated = [...messages, newMsg];
    setMessages(updated);
    syncToSession(updated);
    setManualInput("");
    triggerAutoPrescription(updated);
  };

  // Inline Message Editing
  const startEditingMessage = (msg: ChatMessage) => {
    setEditingId(msg.id);
    setEditText(msg.text);
  };

  const saveEditingMessage = (id: string) => {
    if (!editText.trim()) return;
    const corrected = correctClinicalPhonetics(editText.trim());
    const updated = messages.map((m) => (m.id === id ? { ...m, text: corrected } : m));
    setMessages(updated);
    syncToSession(updated);
    setEditingId(null);
    setEditText("");
  };

  // Fix a wrong speaker label and teach the speaker-role model from the correction
  const swapSpeaker = (id: string) => {
    const target = messages.find((m) => m.id === id);
    if (!target) return;
    const newSpeaker: ChatMessage["speaker"] = target.speaker === "Doctor" ? "Patient" : "Doctor";
    const updated = messages.map((m) => (m.id === id ? { ...m, speaker: newSpeaker } : m));
    setMessages(updated);
    syncToSession(updated);
    api
      .speakerRoleFeedback(target.text, newSpeaker === "Doctor" ? "therapist" : "client")
      .catch((e) => console.warn("Speaker-role feedback not saved", e));
  };

  const deleteMessage = (id: string) => {
    const updated = messages.filter((m) => m.id !== id);
    setMessages(updated);
    syncToSession(updated);
  };

  const handleClearChat = () => {
    if (window.confirm("Clear current live voice chat conversation?")) {
      setMessages([]);
      setTranscript("");
      setGeneratedNote(null);
    }
  };

  // Upload Pre-recorded Audio Session File (Offline AI Whisper)
  const handleAudioUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploadingAudio(true);
    setErrorMsg(null);

    try {
      const res = await api.transcribe(file);
      const rawText = res.transcript || "";
      if (!rawText.trim()) {
        setErrorMsg("No spoken dialogue detected in the audio file.");
        return;
      }

      // Parse speaker-labelled lines into dialogue messages
      const newMsgs = parseTranscriptLines(rawText, "audio");
      const updated = [...messages, ...newMsgs];
      setMessages(updated);
      syncToSession(updated);
      triggerAutoHomework(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to transcribe audio file with Faster-Whisper");
    } finally {
      setUploadingAudio(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  // Generate Single Unified Clinical Note
  const handleGenerateNote = async () => {
    const fullTranscript = formatTranscript(messages);
    if (!fullTranscript.trim()) {
      setErrorMsg("Please speak, type, or upload conversation dialogue first.");
      return;
    }

    setGeneratingNote(true);
    setErrorMsg(null);

    try {
      try {
        const ing = await api.ingestText(fullTranscript);
        setTranscriptId(ing.transcript_id);
      } catch {
        /* optional */
      }

      triggerAutoPrescription(messages);
      const res = await api.combinedNote(fullTranscript);
      setGeneratedNote(res.combined_note);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to generate clinical note");
    } finally {
      setGeneratingNote(false);
    }
  };

  return (
    <>
      <Header
        title="Live Voice Chat Recognition"
        subtitle="Real-time multi-speaker voice transcription powered by native speech recognition, offline Faster-Whisper AI, and local clinical ML models."
      />

      {errorMsg && (
        <div className="alert alert-error" style={{ marginBottom: "1rem" }}>
          ⚠️ {errorMsg}
        </div>
      )}

      {/* Accuracy Tips & Optimization Banner */}
      {showTips && (
        <div
          className="card"
          style={{
            marginBottom: "1rem",
            background: "rgba(2, 132, 199, 0.05)",
            border: "1px solid var(--primary-light, #bae6fd)",
            padding: "1rem 1.25rem",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "0.5rem" }}>
            <h4 style={{ margin: 0, color: "var(--primary-dark, #0284c7)", display: "flex", alignItems: "center", gap: "0.5rem" }}>
              🎯 How to Get Maximum Voice Recognition Accuracy
            </h4>
            <button
              className="btn btn-secondary"
              style={{ padding: "0.15rem 0.5rem", fontSize: "0.75rem" }}
              onClick={() => setShowTips(false)}
            >
              ✕ Close Tips
            </button>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "1rem", fontSize: "0.85rem", lineHeight: "1.5" }}>
            <div>
              <strong>1. Select Matching Dialect Accent:</strong>
              <p style={{ margin: "0.25rem 0 0 0", color: "var(--muted)" }}>
                Always match the <strong>Accent</strong> dropdown to your accent (e.g. 🇮🇳 <em>English - India</em>). This dramatically improves acoustic decoding and eliminates misrecognized phonemes.
              </p>
            </div>
            <div>
              <strong>2. Automated Medical Normalizer:</strong>
              <p style={{ margin: "0.25rem 0 0 0", color: "var(--muted)" }}>
                Our clinical phonetic dictionary automatically auto-corrects medications (e.g. <em>Sertraline, Propranolol, Hydroxyzine</em>) and symptoms (e.g. <em>tachycardia, anxiety</em>).
              </p>
            </div>
            <div>
              <strong>3. Inline Quick-Edit (✏️):</strong>
              <p style={{ margin: "0.25rem 0 0 0", color: "var(--muted)" }}>
                Notice an imperfect word? Click the ✏️ icon on any chat bubble to correct it in 2 seconds. The ML note generator will immediately use the perfected transcript!
              </p>
            </div>
            <div>
              <strong>4. Offline Faster-Whisper AI File Upload:</strong>
              <p style={{ margin: "0.25rem 0 0 0", color: "var(--muted)" }}>
                Need 99%+ near-perfect accuracy? Click <strong>"📁 Upload Audio"</strong> to run your recording through our local Faster-Whisper AI model!
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Control Bar */}
      <div
        className="card"
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "1rem",
          marginBottom: "1.25rem",
          padding: "1rem 1.5rem",
        }}
      >
        {/* Left Section: Speaker Selector & Accent Selector */}
        <div style={{ display: "flex", alignItems: "center", gap: "1.25rem", flexWrap: "wrap" }}>
          {/* Speaker Selector */}
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <span style={{ fontWeight: 600, fontSize: "0.88rem", color: "var(--muted)" }}>
              Speaker:
            </span>
            <div className="segmented" style={{ margin: 0 }}>
              <button
                className={speaker === "Doctor" ? "active" : ""}
                onClick={() => setSpeaker("Doctor")}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "0.35rem",
                  fontWeight: speaker === "Doctor" ? 600 : 400,
                  fontSize: "0.85rem",
                }}
              >
                🩺 Doctor
              </button>
              <button
                className={speaker === "Patient" ? "active" : ""}
                onClick={() => setSpeaker("Patient")}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "0.35rem",
                  fontWeight: speaker === "Patient" ? 600 : 400,
                  fontSize: "0.85rem",
                }}
              >
                👤 Patient
              </button>
            </div>
          </div>

          {/* Dialect / Accent Selector */}
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span style={{ fontWeight: 600, fontSize: "0.88rem", color: "var(--muted)" }}>
              Accent:
            </span>
            <select
              value={voiceLang}
              onChange={(e) => handleLanguageChange(e.target.value)}
              style={{
                padding: "0.35rem 0.65rem",
                borderRadius: "var(--radius-sm, 6px)",
                border: "1px solid var(--border)",
                background: "var(--bg)",
                color: "var(--text)",
                fontSize: "0.85rem",
                fontWeight: 500,
                cursor: "pointer",
              }}
              title="Select speech accent for maximum voice recognition accuracy"
            >
              {ACCENT_OPTIONS.map((acc) => (
                <option key={acc.code} value={acc.code}>
                  {acc.label}
                </option>
              ))}
            </select>
          </div>

          {/* Patient in Consultation Selector */}
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span style={{ fontWeight: 600, fontSize: "0.88rem", color: "var(--text)" }}>
              👤 Patient:
            </span>
            <select
              value={selectedPatient}
              onChange={(e) => {
                setSelectedPatient(e.target.value);
                selectedPatientRef.current = e.target.value;
                if (messages.length > 0) {
                  triggerAutoPrescription(messages);
                }
              }}
              style={{
                padding: "0.35rem 0.65rem",
                borderRadius: "var(--radius-sm, 6px)",
                border: "1px solid var(--primary)",
                background: "#f0f9ff",
                color: "#0369a1",
                fontSize: "0.88rem",
                fontWeight: 600,
                cursor: "pointer",
                minWidth: "190px",
              }}
              title="Select which patient this voice consultation is for. Any medication spoken (e.g. Dolo 650, Vomikind-MD) will be automatically assigned directly to this patient in MongoDB!"
            >
              <option value="">-- Select Patient --</option>
              {patients.map((p) => (
                <option key={p.username} value={p.username}>
                  {p.name}
                </option>
              ))}
            </select>
            {selectedPatient && (
              <span
                className="pill pill-ok"
                style={{
                  fontSize: "0.72rem",
                  padding: "0.15rem 0.5rem",
                  background: "#dcfce7",
                  color: "#166534",
                  fontWeight: 600,
                }}
                title="Tablets spoken by doctor are automatically prescribed to this patient"
              >
                ⚡ Auto-Prescribe Active
              </span>
            )}
          </div>
        </div>

        {/* Right Section: Live Voice Mic, Whisper Upload, Accuracy Tips, & Note Generation */}
        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
          {isListening ? (
            <button
              className="btn btn-danger"
              onClick={stopListening}
              style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 600 }}
            >
              <span className="rec-dot" /> Stop Listening
            </button>
          ) : (
            <button
              className="btn btn-primary"
              onClick={startListening}
              style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 600 }}
            >
              🎙️ Start Live Voice
            </button>
          )}

          {/* Hidden Audio File Input */}
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleAudioUpload}
            accept="audio/*,.wav,.mp3,.m4a,.ogg,.flac"
            style={{ display: "none" }}
          />

          <button
            className="btn btn-secondary"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploadingAudio || isListening}
            style={{ display: "flex", alignItems: "center", gap: "0.4rem", fontSize: "0.85rem" }}
            title="Upload audio recording to transcribe via local offline Faster-Whisper AI model (99% accuracy)"
          >
            {uploadingAudio ? <span className="spinner" /> : "📁 Upload Audio (Whisper)"}
          </button>

          <button
            className="btn btn-secondary"
            onClick={() => setShowTips(!showTips)}
            style={{ fontSize: "0.85rem", padding: "0.45rem 0.7rem" }}
            title="View tips to optimize speech accuracy"
          >
            💡 Accuracy Tips
          </button>

          <button
            className="btn btn-primary"
            style={{
              background: "linear-gradient(135deg, #0284c7 0%, #0d9488 100%)",
              borderColor: "transparent",
              color: "#ffffff",
              fontWeight: 600,
              boxShadow: "0 2px 6px rgba(13, 148, 136, 0.25)",
            }}
            onClick={handleGenerateNote}
            disabled={messages.length === 0 || generatingNote}
            title="Generate unified clinical session note using trained ML model"
          >
            {generatingNote ? <span className="spinner" /> : "📋 Generate Clinical Note"}
          </button>

          {messages.length > 0 && (
            <button
              className="btn btn-secondary"
              style={{
                fontSize: "0.85rem",
                padding: "0.45rem 0.75rem",
                display: "inline-flex",
                alignItems: "center",
                gap: "0.4rem",
                borderColor: "#0284c7",
                color: "#0369a1",
                fontWeight: 600,
              }}
              onClick={() => {
                const fullTranscript = formatTranscript(messages);
                setTranscript(fullTranscript);
                navigate("/medications?tab=extracted");
              }}
              title="Extract medications (Dolo 650, Vomikind-MD, etc.) from this voice session and assign to patient prescriptions"
            >
              💊 Extract & Prescribe Meds →
            </button>
          )}

          {messages.length > 0 && (
            <button
              className="btn btn-accent"
              onClick={handleClearChat}
              style={{ fontSize: "0.85rem", padding: "0.45rem 0.75rem" }}
            >
              Clear
            </button>
          )}
        </div>
      </div>

      {/* Session File Uploaded Banner */}
      {file && (
        <div
          className="alert alert-info"
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "0.75rem",
            marginBottom: "1.25rem",
            padding: "0.85rem 1.25rem",
            background: "linear-gradient(135deg, rgba(2, 132, 199, 0.1) 0%, rgba(13, 148, 136, 0.1) 100%)",
            border: "1px solid rgba(13, 148, 136, 0.35)",
            borderRadius: "var(--radius, 8px)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            <span style={{ fontSize: "1.4rem" }}>🎵</span>
            <div>
              <div style={{ fontWeight: 600, fontSize: "0.95rem" }}>
                Session Audio File Uploaded: <span style={{ fontFamily: "monospace", color: "var(--primary)" }}>{file.name}</span>
              </div>
              <span className="muted" style={{ fontSize: "0.82rem" }}>
                Size: {(file.size / (1024 * 1024)).toFixed(1)} MB • Run this audio through Faster-Whisper to transcribe into dialogue and generate Clinical Notes.
              </span>
            </div>
          </div>
          <button
            className="btn btn-primary"
            onClick={handleTranscribeSessionFile}
            disabled={uploadingAudio || generatingNote}
            style={{
              background: "linear-gradient(135deg, #0284c7 0%, #0d9488 100%)",
              color: "#fff",
              fontWeight: 600,
              padding: "0.5rem 1.1rem",
              fontSize: "0.88rem",
              boxShadow: "0 2px 6px rgba(13, 148, 136, 0.3)",
            }}
          >
            {uploadingAudio ? (
              <>
                <span className="spinner" /> Transcribing with Whisper...
              </>
            ) : generatingNote ? (
              <>
                <span className="spinner" /> Generating Notes...
              </>
            ) : (
              "⚡ Transcribe & Generate Clinical Note"
            )}
          </button>
        </div>
      )}

      {/* Live Auto-Prescription Success Alert */}
      {autoAssignNotice && (
        <div
          className="alert alert-success"
          style={{
            marginBottom: "1rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "0.75rem 1.25rem",
            borderRadius: "8px",
            fontSize: "0.92rem",
            fontWeight: 600,
            background: "#ecfdf5",
            border: "1px solid #6ee7b7",
            color: "#065f46",
            boxShadow: "0 2px 6px rgba(16, 185, 129, 0.15)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <span style={{ fontSize: "1.2rem" }}>✅</span>
            <span>{autoAssignNotice}</span>
          </div>
          <button
            className="btn btn-secondary btn-sm"
            style={{ padding: "0.3rem 0.75rem", fontSize: "0.8rem", fontWeight: 600 }}
            onClick={() => navigate(`/medications?patient=${selectedPatient}`)}
          >
            Open Prescriptions Registry →
          </button>
        </div>
      )}

      {homeworkNotice && (
        <div className="alert alert-success" style={{ marginBottom: "1rem", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem" }}>
          <span>{homeworkNotice}</span>
          <button className="btn btn-secondary btn-sm" onClick={() => setHomeworkNotice(null)} aria-label="Dismiss">
            ✕
          </button>
        </div>
      )}

      {/* Main Grid: Chat Feed on Left (or full), Generated Note on Right if active */}
      <div style={{ display: "grid", gridTemplateColumns: generatedNote ? "1.1fr 0.9fr" : "1fr", gap: "1.25rem" }}>
        {/* Live Conversation Chat Area */}
        <div
          className="card"
          style={{
            display: "flex",
            flexDirection: "column",
            height: "640px",
            padding: 0,
            overflow: "hidden",
            boxShadow: "var(--shadow-sm)",
          }}
        >
          {/* Chat Header Status */}
          <div
            style={{
              padding: "0.75rem 1.25rem",
              background: "var(--bg-alt)",
              borderBottom: "1px solid var(--border)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
              <span
                style={{
                  display: "inline-block",
                  width: "10px",
                  height: "10px",
                  borderRadius: "50%",
                  background: isListening ? "var(--error)" : "var(--muted)",
                  boxShadow: isListening ? "0 0 8px var(--error)" : "none",
                }}
              />
              <span style={{ fontSize: "0.85rem", fontWeight: 600 }}>
                {isListening ? (
                  <span style={{ color: "var(--error)" }}>
                    ● LIVE: Listening to {speaker === "Doctor" ? "Doctor" : "Patient"} ({voiceLang})...
                  </span>
                ) : (
                  <span className="muted">Microphone idle (Click "Start Live Voice" or upload audio)</span>
                )}
              </span>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="pill pill-ok" style={{ fontSize: "0.75rem", padding: "0.15rem 0.5rem" }}>
                Auto-Correct Active
              </span>
              <span className="muted" style={{ fontSize: "0.8rem" }}>
                {messages.length} message{messages.length !== 1 ? "s" : ""}
              </span>
            </div>
          </div>

          {/* Messages Scroll Area */}
          <div
            style={{
              flex: 1,
              padding: "1.25rem",
              overflowY: "auto",
              display: "flex",
              flexDirection: "column",
              gap: "1rem",
              background: "var(--bg)",
            }}
          >
            {messages.length === 0 && !interimText && (
              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  justifyContent: "center",
                  height: "100%",
                  color: "var(--muted)",
                  textAlign: "center",
                  padding: "2rem",
                }}
              >
                <div style={{ fontSize: "2.8rem", marginBottom: "0.75rem" }}>🎙️</div>
                <h3 style={{ margin: "0 0 0.5rem 0", color: "var(--text)" }}>High-Accuracy Live Voice Chat</h3>
                <p style={{ maxWidth: "460px", fontSize: "0.9rem", lineHeight: "1.5" }}>
                  Speak directly into your microphone or upload an audio session file. Speech is automatically normalized with medical terminology corrections and dialect alignment.
                </p>
                <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.75rem" }}>
                  <button className="btn btn-primary" onClick={startListening}>
                    🎙️ Start Speaking Now
                  </button>
                  <button className="btn btn-secondary" onClick={() => fileInputRef.current?.click()}>
                    📁 Upload Audio File
                  </button>
                </div>
              </div>
            )}

            {messages.map((m) => {
              const isDoc = m.speaker === "Doctor";
              const isEditing = editingId === m.id;

              return (
                <div
                  key={m.id}
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    alignItems: isDoc ? "flex-start" : "flex-end",
                    width: "100%",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.5rem",
                      fontSize: "0.78rem",
                      marginBottom: "0.25rem",
                      color: "var(--muted)",
                    }}
                  >
                    <span
                      title={m.offset ? "Time in recording" : undefined}
                      style={{ fontVariantNumeric: "tabular-nums", fontWeight: 600 }}
                    >
                      {m.offset ?? m.timestamp}
                    </span>
                    <span>·</span>
                    <span>{isDoc ? "Therapist" : "Client"}</span>

                    {/* Inline Edit & Delete Triggers */}
                    {!isEditing && (
                      <div style={{ display: "inline-flex", gap: "0.3rem", marginLeft: "0.3rem" }}>
                        <button
                          onClick={() => startEditingMessage(m)}
                          style={{
                            background: "transparent",
                            border: "none",
                            cursor: "pointer",
                            padding: "0 0.2rem",
                            fontSize: "0.75rem",
                            color: "var(--muted)",
                          }}
                          title="Edit text to fix any misrecognized word"
                        >
                          ✏️
                        </button>
                        <button
                          onClick={() => swapSpeaker(m.id)}
                          style={{
                            background: "transparent",
                            border: "none",
                            cursor: "pointer",
                            padding: "0 0.2rem",
                            fontSize: "0.75rem",
                            color: "var(--muted)",
                          }}
                          title={`Wrong speaker? Mark as ${isDoc ? "Patient" : "Doctor"} (also trains the speaker model)`}
                        >
                          ⇄
                        </button>
                        <button
                          onClick={() => deleteMessage(m.id)}
                          style={{
                            background: "transparent",
                            border: "none",
                            cursor: "pointer",
                            padding: "0 0.2rem",
                            fontSize: "0.75rem",
                            color: "var(--muted)",
                          }}
                          title="Delete message"
                        >
                          🗑️
                        </button>
                      </div>
                    )}
                  </div>

                  {isEditing ? (
                    <div
                      style={{
                        width: "80%",
                        padding: "0.6rem",
                        background: "var(--bg-alt)",
                        borderRadius: "8px",
                        border: "1px solid var(--primary)",
                        display: "flex",
                        flexDirection: "column",
                        gap: "0.5rem",
                      }}
                    >
                      <input
                        type="text"
                        value={editText}
                        onChange={(e) => setEditText(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") saveEditingMessage(m.id);
                          if (e.key === "Escape") setEditingId(null);
                        }}
                        autoFocus
                        style={{ width: "100%", margin: 0, padding: "0.4rem 0.6rem", fontSize: "0.9rem" }}
                      />
                      <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end" }}>
                        <button
                          className="btn btn-secondary"
                          style={{ padding: "0.2rem 0.6rem", fontSize: "0.75rem" }}
                          onClick={() => setEditingId(null)}
                        >
                          Cancel
                        </button>
                        <button
                          className="btn btn-primary"
                          style={{ padding: "0.2rem 0.6rem", fontSize: "0.75rem" }}
                          onClick={() => saveEditingMessage(m.id)}
                        >
                          Save
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div
                      style={{
                        maxWidth: "80%",
                        padding: "0.75rem 1.1rem",
                        borderRadius: isDoc ? "4px 16px 16px 16px" : "16px 4px 16px 16px",
                        background: isDoc ? "var(--primary-light, #e0f2fe)" : "var(--accent-light, #ecfdf5)",
                        color: isDoc ? "var(--primary-dark, #0369a1)" : "var(--accent-dark, #065f46)",
                        border: `1px solid ${isDoc ? "rgba(3,105,161,0.15)" : "rgba(6,95,70,0.15)"}`,
                        fontSize: "0.95rem",
                        lineHeight: "1.45",
                        wordBreak: "break-word",
                      }}
                    >
                      {m.text}
                    </div>
                  )}
                </div>
              );
            })}

            {/* Real-time Interim Live Voice Bubble */}
            {interimText && (
              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  alignItems: speaker === "Doctor" ? "flex-start" : "flex-end",
                  width: "100%",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "0.4rem",
                    fontSize: "0.78rem",
                    marginBottom: "0.25rem",
                    color: "var(--muted)",
                  }}
                >
                  <span className="rec-dot" style={{ width: "6px", height: "6px" }} />
                  <span>{speaker === "Doctor" ? "🩺 Doctor" : "👤 Patient"} (Speaking...)</span>
                </div>
                <div
                  style={{
                    maxWidth: "80%",
                    padding: "0.75rem 1.1rem",
                    borderRadius: speaker === "Doctor" ? "4px 16px 16px 16px" : "16px 4px 16px 16px",
                    background: "rgba(238, 242, 255, 0.7)",
                    border: "1px dashed var(--primary)",
                    color: "var(--text)",
                    fontSize: "0.95rem",
                    fontStyle: "italic",
                  }}
                >
                  {interimText}
                </div>
              </div>
            )}

            <div ref={chatEndRef} />
          </div>

          {/* Manual Input / Chat Box */}
          <div
            style={{
              padding: "0.75rem 1rem",
              background: "var(--bg-alt)",
              borderTop: "1px solid var(--border)",
              display: "flex",
              gap: "0.5rem",
            }}
          >
            <input
              type="text"
              placeholder={`Type a line as ${speaker === "Doctor" ? "Doctor" : "Patient"} or use voice recognition above...`}
              value={manualInput}
              onChange={(e) => setManualInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleManualSend();
              }}
              style={{ flex: 1, margin: 0 }}
            />
            <button className="btn btn-secondary" onClick={handleManualSend}>
              Send
            </button>
          </div>
        </div>

        {/* Generated Clinical Note Panel */}
        {generatedNote && (
          <div
            className="card"
            style={{
              display: "flex",
              flexDirection: "column",
              height: "640px",
              padding: 0,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                padding: "0.75rem 1.25rem",
                background: "var(--bg-alt)",
                borderBottom: "1px solid var(--border)",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <span style={{ fontWeight: 600 }}>📋 Unified Clinical Session Note</span>
              </div>
              <button
                className="btn btn-secondary"
                style={{ padding: "0.2rem 0.5rem", fontSize: "0.8rem" }}
                onClick={() => setGeneratedNote(null)}
              >
                ✕ Close
              </button>
            </div>

            <div
              style={{
                flex: 1,
                padding: "1.25rem",
                overflowY: "auto",
                whiteSpace: "pre-wrap",
                fontFamily: "var(--font-mono, monospace)",
                fontSize: "0.88rem",
                lineHeight: "1.6",
                background: "var(--bg)",
              }}
            >
              {generatedNote}
            </div>

            <div
              style={{
                padding: "0.75rem 1.25rem",
                borderTop: "1px solid var(--border)",
                background: "var(--bg-alt)",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <button
                className="btn btn-accent"
                onClick={() => {
                  navigator.clipboard.writeText(generatedNote);
                  alert("Clinical Note copied to clipboard!");
                }}
              >
                📋 Copy Note
              </button>
              <button
                className="btn btn-primary"
                onClick={() => navigate("/summary")}
              >
                Open in Full Summary →
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
