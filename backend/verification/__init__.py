"""Independent checking of the tutor's final answers with SymPy (Phase 1).

Only verify(), verify_chat_reply() and VerificationResult are needed outside this package. Model
output is only ever *parsed* (parser.py), never executed.
"""

from verification.verifier import VerificationResult, verify, verify_chat_reply

__all__ = ["VerificationResult", "verify", "verify_chat_reply"]
