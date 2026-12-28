const states = {
  ACTIVE: ['Active', 'danger'],
  REVOKED: ['Revoked', 'neutral'],
  EXPIRED: ['Expired', 'neutral'],
  INVALID: ['Invalid', 'neutral'],
  UNKNOWN: ['Unknown', 'warning'],
  UNSUPPORTED: ['Unsupported', 'warning'],
  BLOCKED: ['Blocked', 'danger'],
  HOLD: ['Hold', 'warning'],
  REOPENED: ['Reopened', 'danger'],
  RECOVERED: ['Recovered', 'neutral'],
  COMPLETE: ['Complete in scope', 'neutral'],
  PARTIAL: ['Partial coverage', 'warning'],
  FAILED: ['Scan failed', 'danger'],
  ISSUER_ROTATION_VERIFIED: ['Issuer rotation verified', 'warning'],
  REMEDIATION_VERIFIED: ['Remediation verified', 'success'],
};

export function statusDisplay(status, accepted) {
  if (status === 'REMEDIATION_VERIFIED' && accepted !== true) return states.HOLD;
  return states[status] ?? ['Not assessed', 'neutral'];
}
