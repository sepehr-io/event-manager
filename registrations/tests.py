from datetime import timedelta
from decimal import Decimal
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone
from accounts.models import User
from events.factory import make_event, make_user
from events.models import DiscountCode, Event
from .models import Registration, Ticket
from .services import cancel, check_in, promote_from_waitlist, register


def make_code(event, code='SAVE20', percent=20, max_uses=5):
    return DiscountCode.objects.create(
        event=event,
        code=code,
        percent=percent,
        max_uses=max_uses,
        valid_until=timezone.now() + timedelta(days=1),
    )


class ServiceTests(TestCase):
    def setUp(self):
        self.event = make_event(capacity=1)
        self.a, self.b, self.c = make_user('a'), make_user('b'), make_user('c')
    def test_register_confirms_and_issues_ticket(self):
        reg = register(self.a, self.event)
        self.assertEqual(reg.status, Registration.Status.CONFIRMED)
        self.assertTrue(Ticket.objects.filter(registration=reg).exists())
    def test_register_waitlists_when_full(self):
        register(self.a, self.event)
        reg = register(self.b, self.event)
        self.assertEqual(reg.status, Registration.Status.WAITLISTED)
        self.assertFalse(Ticket.objects.filter(registration=reg).exists())

    def test_duplicate_registration_rejected(self):
        register(self.a, self.event)
        with self.assertRaises(ValidationError):
            register(self.a, self.event)
        self.assertEqual(Registration.objects.count(), 1)

    def test_closed_event_rejected(self):
        draft = make_event(status=Event.Status.DRAFT)
        with self.assertRaises(ValidationError):
            register(self.a, draft)

    def test_discount_code_applied(self):
        code = make_code(self.event)
        reg = register(self.a, self.event, ' save20 ')
        self.assertEqual(reg.discount_percent, 20)
        self.assertEqual(reg.price_paid, Decimal('80.00'))
        code.refresh_from_db()
        self.assertEqual(code.used_count, 1)

    def test_invalid_discount_code_rejected_and_nothing_saved(self):
        with self.assertRaises(ValidationError):
            register(self.a, self.event, 'NOPE')
        self.assertEqual(Registration.objects.count(), 0)

    def test_cancel_promotes_first_waitlisted(self):
        ra = register(self.a, self.event)
        rb = register(self.b, self.event)
        rc = register(self.c, self.event)
        cancel(ra)
        for r in (ra, rb, rc):
            r.refresh_from_db()
        self.assertEqual(ra.status, Registration.Status.CANCELLED)
        self.assertEqual(rb.status, Registration.Status.CONFIRMED)
        self.assertEqual(rc.status, Registration.Status.WAITLISTED)
        self.assertTrue(Ticket.objects.filter(registration=rb).exists())
        self.assertFalse(Ticket.objects.filter(registration=ra).exists())

    def test_cancel_waitlisted_does_not_free_a_seat(self):
        ra = register(self.a, self.event)
        rb = register(self.b, self.event)
        cancel(rb)
        ra.refresh_from_db()
        self.assertEqual(ra.status, Registration.Status.CONFIRMED)
        self.assertEqual(self.event.seats_left(), 0)

    def test_reregister_after_cancel_reuses_row_and_goes_to_back(self):
        ra = register(self.a, self.event)
        rb = register(self.b, self.event)
        cancel(ra)  # b gets promoted
        again = register(self.a, self.event)
        self.assertEqual(again.pk, ra.pk)
        self.assertEqual(again.status, Registration.Status.WAITLISTED)
        self.assertIsNone(again.cancelled_at)
        self.assertEqual(Registration.objects.filter(user=self.a).count(), 1)
        rb.refresh_from_db()
        self.assertEqual(rb.status, Registration.Status.CONFIRMED)

    def test_cannot_cancel_after_start(self):
        started = make_event(starts_in_days=-1, capacity=1)
        confirmed = Registration.objects.create(
            user=self.a, event=started, status=Registration.Status.CONFIRMED
        )
        waiting = Registration.objects.create(
            user=self.b, event=started, status=Registration.Status.WAITLISTED
        )
        with self.assertRaises(ValidationError):
            cancel(confirmed)
        confirmed.refresh_from_db()
        waiting.refresh_from_db()
        self.assertEqual(confirmed.status, Registration.Status.CONFIRMED)
        self.assertEqual(waiting.status, Registration.Status.WAITLISTED)

    def test_cancel_permissions(self):
        reg = register(self.a, self.event)
        with self.assertRaises(PermissionDenied):
            cancel(reg, actor=self.b)
        reg.refresh_from_db()
        self.assertEqual(reg.status, Registration.Status.CONFIRMED)
        admin = User.objects.create_superuser('boss', 'boss@x.com', 'pass12345')
        cancel(reg, actor=admin)
        reg.refresh_from_db()
        self.assertEqual(reg.status, Registration.Status.CANCELLED)

    def test_promote_after_capacity_increase(self):
        register(self.a, self.event)
        register(self.b, self.event)
        register(self.c, self.event)
        self.event.capacity = 3
        self.event.save()
        promoted = promote_from_waitlist(self.event)
        self.assertEqual([r.user for r in promoted], [self.b, self.c])
        self.assertEqual(Ticket.objects.count(), 3)

    def test_emails_are_sent_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            ra = register(self.a, self.event)
            register(self.b, self.event)
        self.assertEqual(len(mail.outbox), 2)
        with self.captureOnCommitCallbacks(execute=True):
            cancel(ra)
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(mail.outbox[-1].to, [self.b.email])

    def test_check_in_success(self):
        reg = register(self.a, self.event)
        code = Ticket.objects.get(registration=reg).code
        ticket = check_in(code, self.event, self.event.organizer)
        self.assertTrue(ticket.is_checked_in)

    def test_check_in_wrong_event(self):
        reg = register(self.a, self.event)
        code = Ticket.objects.get(registration=reg).code
        other = make_event(organizer=self.event.organizer)
        with self.assertRaises(ValidationError):
            check_in(code, other, other.organizer)

    def test_check_in_twice(self):
        reg = register(self.a, self.event)
        code = Ticket.objects.get(registration=reg).code
        check_in(code, self.event, self.event.organizer)
        with self.assertRaises(ValidationError):
            check_in(code, self.event, self.event.organizer)

    def test_check_in_by_non_organizer_denied(self):
        reg = register(self.a, self.event)
        code = Ticket.objects.get(registration=reg).code
        with self.assertRaises(PermissionDenied):
            check_in(code, self.event, self.b)

    def test_check_in_after_cancel_fails(self):
        reg = register(self.a, self.event)
        code = Ticket.objects.get(registration=reg).code
        cancel(reg)
        with self.assertRaises(ValidationError):
            check_in(code, self.event, self.event.organizer)


