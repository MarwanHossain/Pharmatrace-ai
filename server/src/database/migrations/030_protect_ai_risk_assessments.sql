-- Migration 030: Enforce Immutability on AI Risk Assessments
-- Protects ai_risk_assessments against unauthorized updates or deletions so
-- probabilistic decision-support assessments remain preserved as part of the regulatory audit trail.

DROP TRIGGER IF EXISTS trg_prevent_ai_risk_assessments_update;
CREATE TRIGGER trg_prevent_ai_risk_assessments_update
BEFORE UPDATE ON ai_risk_assessments
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'ai_risk_assessments records are strictly immutable and cannot be updated';
END;

DROP TRIGGER IF EXISTS trg_prevent_ai_risk_assessments_delete;
CREATE TRIGGER trg_prevent_ai_risk_assessments_delete
BEFORE DELETE ON ai_risk_assessments
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'ai_risk_assessments records are strictly immutable and cannot be deleted';
END;
