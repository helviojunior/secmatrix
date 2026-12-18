import re


def _parse_blacklist(raw):
    return {w.strip().lower() for w in raw.split(',') if w.strip()}


def get_effective_policy(user):
    """
    Return the effective password policy for a user.
    Company policy takes precedence over system policy for rules,
    but blacklist words are always merged (system + company).
    Returns a dict with policy fields.
    """
    from secmatrix.dbmodels.password_policy import PasswordPolicy
    from secmatrix.dbmodels.company_password_policy import CompanyPasswordPolicy

    sp = PasswordPolicy.get_active()
    system_blacklist = _parse_blacklist(sp.blacklist_words)

    # Check if user belongs to a company with a custom policy
    membership = user.company_memberships.select_related('company__password_policy').first()
    if membership:
        try:
            cp = membership.company.password_policy
            if cp and cp.enabled:
                merged_blacklist = system_blacklist | _parse_blacklist(cp.blacklist_words)
                return {
                    'min_length': cp.min_length,
                    'require_uppercase': cp.require_uppercase,
                    'require_lowercase': cp.require_lowercase,
                    'require_special_char': cp.require_special_char,
                    'blacklist_words': sorted(merged_blacklist),
                }
        except CompanyPasswordPolicy.DoesNotExist:
            pass

    # Fall back to system policy
    return {
        'min_length': sp.min_length,
        'require_uppercase': sp.require_uppercase,
        'require_lowercase': sp.require_lowercase,
        'require_special_char': sp.require_special_char,
        'blacklist_words': sorted(system_blacklist),
    }


def password_checks(password, policy):
    """
    Evaluate ``password`` against ``policy`` as a list of individual checks.

    Returns a list of ``{"key", "ok", "params"}`` dicts — one per *active* rule
    (optional rules the policy does not require are omitted) — so the UI can
    render a live requirements checklist straight from the real effective policy
    instead of hard-coding the rules. ``key`` is an i18n key under
    ``setup.check.*``; ``params`` carries any interpolation values (e.g. the
    minimum length). This is the single source of truth shared with
    :func:`validate_password` below.
    """
    checks = [{
        'key': 'setup.check.minLength',
        'ok': len(password) >= policy['min_length'],
        'params': {'min': policy['min_length']},
    }]

    if policy['require_uppercase']:
        checks.append({
            'key': 'setup.check.upper',
            'ok': bool(re.search(r'[A-Z]', password)),
            'params': {},
        })
    if policy['require_lowercase']:
        checks.append({
            'key': 'setup.check.lower',
            'ok': bool(re.search(r'[a-z]', password)),
            'params': {},
        })
    if policy['require_special_char']:
        checks.append({
            'key': 'setup.check.special',
            'ok': bool(re.search(r'[^a-zA-Z0-9]', password)),
            'params': {},
        })

    blacklist = [w for w in policy['blacklist_words'] if w]
    if blacklist:
        password_lower = password.lower()
        matched = [w for w in blacklist if w in password_lower]
        if matched:
            # Name the offending term(s) so the user knows what to remove.
            checks.append({
                'key': 'setup.check.hasBlacklist',
                'ok': False,
                'params': {'word': '", "'.join(matched)},
            })
        else:
            checks.append({
                'key': 'setup.check.noBlacklist',
                'ok': True,
                'params': {},
            })

    return checks


def validate_password(password, policy):
    """
    Validate a password against the given policy dict.
    Returns a list of error messages (empty = valid).
    """
    errors = []

    if len(password) < policy['min_length']:
        errors.append(f'A senha deve ter no mínimo {policy["min_length"]} caracteres.')

    if policy['require_uppercase'] and not re.search(r'[A-Z]', password):
        errors.append('A senha deve conter pelo menos uma letra maiúscula.')

    if policy['require_lowercase'] and not re.search(r'[a-z]', password):
        errors.append('A senha deve conter pelo menos uma letra minúscula.')

    if policy['require_special_char'] and not re.search(r'[^a-zA-Z0-9]', password):
        errors.append('A senha deve conter pelo menos um caractere especial.')

    password_lower = password.lower()
    for word in policy['blacklist_words']:
        if word and word in password_lower:
            errors.append(f'A senha não pode conter a palavra "{word}".')

    return errors
