from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from accounts.models import User
from events.models import DiscountCode, Event
from .models import Registration, Ticket

def _notify(user, subject, body):
    """send email only after the transaction commits"""
    transaction.on_commit(
        lambda: send_mail(subject, body, None, [user.email], fail_silently=True)
    )

def _lock_event(event):
    """locks the event row! every capacity decision is serialized on it"""
    return Event.objects.select_for_update().get(pk=event.pk)

def _issue_ticket(registration):
    Ticket.objects.filter(registration=registration).delete()
    return Ticket.objects.create(registration=registration)

@transaction.atomic
def register(user, event, code=None):
    event = _lock_event(event)

    if not event.is_open_for_registration():
        raise ValidationError('registration is closed for this event')

    registration = Registration.objects.filter(user=user, event=event).first()
    if registration and registration.status != Registration.Status.CANCELLED:
        raise ValidationError('you are already registered for this event')

    discount_percent = 0
    if code and code.strip():
        discount = DiscountCode.objects.filter(event=event, code=code.strip().upper()).first()
        if discount is None or not discount.redeem():
            raise ValidationError('discount code is invalid or expired')
        discount_percent = discount.percent

    status = (
        Registration.Status.CONFIRMED
        if event.seats_left() > 0
        else Registration.Status.WAITLISTED
    )

    if registration:  # re-registering after a cancel: reuse the row, go to the back of the queue
        registration.status = status
        registration.discount_percent = discount_percent
        registration.cancelled_at = None
        registration.created_at = timezone.now()
        registration.save()
    else:
        registration = Registration.objects.create(
            user=user,
            event=event,
            status=status,
            discount_percent=discount_percent,
        )

    if status == Registration.Status.CONFIRMED:
        _issue_ticket(registration)
        _notify(
            user,
            f'Registration confirmed: {event.title}',
            f'Your registration for {event.title} is confirmed. '
            f'Your ticket is available in your account',
        )
    else:
        _notify(
            user,
            f'you are on the waitlist: {event.title}',
            f'{event.title} is full. you are on the waitlist and we will '
            f'email you if a seat becomes available',
        )
    return registration


# ---------- promote (FR-27, FR-40) ----------
@transaction.atomic
def promote_from_waitlist(event):
    """fill free seats from the waitlist, returns promoted registrations"""
    event = _lock_event(event)
    if event.status != Event.Status.PUBLISHED:
        return []

    promoted = []
    while event.seats_left() > 0:
        nxt = (
            Registration.objects.select_related('user')
            .filter(event=event, status=Registration.Status.WAITLISTED)
            .order_by('created_at', 'pk')
            .first()
        )
        if nxt is None:
            break
        nxt.confirm()
        _issue_ticket(nxt)
        _notify(
            nxt.user,
            f'a seat opened up: {event.title}',
            f'good news! Your registration for {event.title} is now confirmed',
        )
        promoted.append(nxt)
    return promoted


# ---------- cancel (FR-26, FR-28) ----------
@transaction.atomic
def cancel(registration, actor=None):
    # lock the event first (same order as register) to avoid deadlocks.
    event = Event.objects.select_for_update().get(pk=registration.event_id)
    registration = Registration.objects.select_related('event').get(pk=registration.pk)

    if (
        actor is not None
        and actor.pk != registration.user_id
        and actor.role != User.Role.ADMIN
    ):
        raise PermissionDenied('you cannot cancel someone else registration.')

    was_confirmed = registration.status == Registration.Status.CONFIRMED
    registration.cancel()  # validates: not already cancelled, event not started
    Ticket.objects.filter(registration=registration).delete()

    if was_confirmed:
        promote_from_waitlist(event)
    return registration


# ---------- check-in (FR-31, FR-32) ----------
@transaction.atomic
def check_in(code, event, actor):
    if actor.role != User.Role.ADMIN and event.organizer_id != actor.pk:
        raise PermissionDenied('only the event organizer can check attendees in')

    ticket = (
        Ticket.objects.select_for_update(of=('self',))
        .select_related('registration')
        .filter(code=(code or '').strip())
        .first()
    )
    if ticket is None:
        raise ValidationError('invalid ticket code')
    if ticket.registration.event_id != event.pk:
        raise ValidationError('this ticket belongs to another event')

    ticket.check_in()  # rejects inactive registrations and used tickets
    return ticket