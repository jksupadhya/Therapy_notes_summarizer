"""
========================================================================================
Database Layer for Therapy Notes Summarizer
========================================================================================
Pure MongoDB Atlas backend. All data is stored in the cloud via MongoDB Atlas.
Connection is configured via MONGODB_URI in .env.
========================================================================================
"""

from backend.mongo_db import (
    # Connection & Initialization
    init_mongo,
    is_connected,
    get_db,
    get_mongo_uri,
    get_db_name,
    status,

    # Password utilities
    hash_password,
    verify_password,

    # User management
    create_user,
    authenticate_user,
    find_user_by_identifier,
    store_reset_code,
    verify_and_clear_reset_code,
    reset_user_password,

    # Security audit
    log_security_event,
    get_security_audit_logs,

    # Patient check-ins
    add_patient_checkin,
    get_patient_checkins,

    # Patient goals
    get_patient_goals,
    toggle_patient_goal,
    add_patient_goal,
    delete_patient_goal,

    # Patient medications & prescriptions
    get_patient_medications,
    add_patient_medication,
    delete_patient_medication,
    update_patient_medication,
    get_all_patient_prescriptions,

    # Direct messaging
    send_direct_message,
    get_conversation_messages,
    get_doctor_chat_threads,
    get_patient_chat_threads,
    mark_messages_read,

    # Patient summary & demographic profile
    get_all_patients_summary,
    update_patient_profile,
    set_user_photo,
    get_doctor_profile,
    update_doctor_profile,
    add_patient_document,
    list_patient_documents,
    get_patient_document,
    delete_patient_document,

    # Appointments
    db_list_appointments,
    db_get_booked_slots,
    db_check_slot_available,
    db_create_appointment,
    db_update_appointment,
    db_delete_appointment,

    # Transactions & billing
    create_transaction,
    get_transactions,
    get_transaction_by_id,
    update_transaction_status,
    delete_transaction,

    # Patient summarized clinical notes
    save_patient_note,
    get_patient_notes,
    get_patient_note_by_id,
    update_patient_note,
    delete_patient_note,
)


def is_using_mongo() -> bool:
    """Always True — this project uses MongoDB Atlas exclusively."""
    return True


def init_db():
    """Initialize MongoDB Atlas connection, create indexes, and seed default data."""
    success = init_mongo()
    if success:
        print("[Database] Connected to MongoDB Atlas Cloud database.")
    else:
        # Keep the API available when Atlas credentials are missing or invalid.
        # Database-backed endpoints will report their own errors when used.
        info = status()
        if not info["uri_configured"]:
            reason = "MONGODB_URI is not set in this environment (Render: Environment tab; local: .env)."
        else:
            reason = (f"the connection failed ({info['last_error'] or 'unknown error'}). "
                      "Check the URI/password, and Atlas Network Access (allow 0.0.0.0/0 for Render).")
        print(f"[Database] MongoDB Atlas unavailable: {reason}")


# Initialize upon import
init_db()
