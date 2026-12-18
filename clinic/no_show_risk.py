from datetime import date


def no_show_risk(appointment):
    """Estimate a 0-100 no-show risk score using appointment and patient history."""
    risk = 20
    patient = appointment.patient
    history = patient.appointments.all()
    past_no_shows = history.filter(status='no_show').count()
    past_total = history.count()
    if past_total:
        risk += int((past_no_shows / past_total) * 40)
    lead = (appointment.date - date.today()).days
    if lead > 14:
        risk += 15
    elif lead > 7:
        risk += 8
    if appointment.time and appointment.time.hour < 10:
        risk += 10
    if not patient.phone or patient.phone.strip('0') == '':
        risk += 10
    return max(5, min(risk, 95))


def risk_band(score):
    if score >= 66:
        return ('High', 'danger')
    if score >= 40:
        return ('Medium', 'warning')
    return ('Low', 'success')
