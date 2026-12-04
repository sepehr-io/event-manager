from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import User
from events.factory import make_event, make_user
from events.models import Category, Event
from registrations import services
from registrations.models import Registration, Ticket
from reviews.models import Review


class AccountViewTests(TestCase):
    def signup_data(self, **overrides):
        data = {
            'username': 'new',
            'email': 'New@X.com',
            'first_name': 'N',
            'last_name': 'U',
            'phone': '',
            'password1': 'Str0ng-pass-123',
            'password2': 'Str0ng-pass-123',
        }
        data.update(overrides)
        return data

    def test_signup_creates_attendee(self):
        r = self.client.post(reverse('accounts:signup'), self.signup_data())
        self.assertRedirects(r, reverse('accounts:login'))
        user = User.objects.get(username='new')
        self.assertEqual(user.role, User.Role.ATTENDEE)
        self.assertEqual(user.email, 'new@x.com')

    def test_duplicate_email_rejected(self):
        make_user('a')  # a@x.com
        r = self.client.post(
            reverse('accounts:signup'),
            self.signup_data(username='other', email='A@x.com'),
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_login(self):
        make_user('a')
        r = self.client.post(
            reverse('accounts:login'), {'username': 'a', 'password': 'pass12345'}
        )
        self.assertEqual(r.status_code, 302)

    def test_become_organizer(self):
        user = make_user('a')
        self.client.force_login(user)
        self.client.post(reverse('accounts:become_organizer'))
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.ORGANIZER)


class EventViewTests(TestCase):
    def test_list_shows_only_published(self):
        published = make_event()
        draft = make_event(organizer=published.organizer, status=Event.Status.DRAFT)
        Event.objects.filter(pk=draft.pk).update(title='Secret Draft')
        r = self.client.get(reverse('events:list'))
        self.assertContains(r, 'Django Workshop')
        self.assertNotContains(r, 'Secret Draft')

    def test_search_and_category_filter(self):
        event = make_event()
        url = reverse('events:list')
        self.assertContains(self.client.get(url, {'q': 'django'}), event.title)
        self.assertContains(self.client.get(url, {'q': 'nomatch'}), 'No events found')
        self.assertContains(self.client.get(url, {'category': 'workshop'}), event.title)

    def test_draft_hidden_from_public_but_visible_to_owner(self):
        event = make_event(status=Event.Status.DRAFT)
        url = reverse('events:detail', args=[event.slug])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(event.organizer)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_anonymous_sees_login_prompt(self):
        event = make_event()
        r = self.client.get(reverse('events:detail', args=[event.slug]))
        self.assertContains(r, 'Log in to register')

    def test_attendee_cannot_create_event(self):
        self.client.force_login(make_user('att'))
        self.assertEqual(self.client.get(reverse('events:create')).status_code, 403)

    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse('events:create'))
        self.assertEqual(r.status_code, 302)
        self.assertIn('/accounts/login/', r.url)

    def test_other_organizer_cannot_edit(self):
        event = make_event()
        self.client.force_login(make_user('org2', User.Role.ORGANIZER))
        r = self.client.get(reverse('events:edit', args=[event.slug]))
        self.assertEqual(r.status_code, 403)

    def test_organizer_creates_draft_and_publishes(self):
        organizer = make_user('org', User.Role.ORGANIZER)
        category = Category.objects.create(name='Talk')
        self.client.force_login(organizer)
        start = timezone.now() + timedelta(days=3)
        fmt = '%Y-%m-%dT%H:%M'
        data = {
            'title': 'My Talk',
            'category': category.pk,
            'description': 'd',
            'location': 'Hall',
            'start_at': start.strftime(fmt),
            'end_at': (start + timedelta(hours=1)).strftime(fmt),
            'capacity': 5,
            'price': '0',
        }
        r = self.client.post(reverse('events:create'), data)
        self.assertEqual(r.status_code, 302)
        event = Event.objects.get(title='My Talk')
        self.assertEqual(event.status, Event.Status.DRAFT)
        self.assertEqual(event.organizer, organizer)
        self.client.post(reverse('events:publish', args=[event.slug]))
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.PUBLISHED)

    def test_invalid_dates_rejected(self):
        organizer = make_user('org', User.Role.ORGANIZER)
        category = Category.objects.create(name='Talk')
        self.client.force_login(organizer)
        start = timezone.now() + timedelta(days=3)
        fmt = '%Y-%m-%dT%H:%M'
        data = {
            'title': 'Bad Dates',
            'category': category.pk,
            'description': 'd',
            'location': 'Hall',
            'start_at': start.strftime(fmt),
            'end_at': (start - timedelta(hours=1)).strftime(fmt),
            'capacity': 5,
            'price': '0',
        }
        r = self.client.post(reverse('events:create'), data)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Event.objects.filter(title='Bad Dates').exists())


class RegistrationViewTests(TestCase):
    def setUp(self):
        self.event = make_event(capacity=1)
        self.a, self.b = make_user('a'), make_user('b')

    def test_register_creates_ticket(self):
        self.client.force_login(self.a)
        url = reverse('registrations:register', args=[self.event.slug])
        r = self.client.post(url)
        self.assertRedirects(r, reverse('events:detail', args=[self.event.slug]))
        registration = Registration.objects.get(user=self.a)
        self.assertEqual(registration.status, Registration.Status.CONFIRMED)
        self.assertTrue(Ticket.objects.filter(registration=registration).exists())

    def test_second_user_is_waitlisted(self):
        services.register(self.a, self.event)
        self.client.force_login(self.b)
        self.client.post(reverse('registrations:register', args=[self.event.slug]))
        self.assertEqual(
            Registration.objects.get(user=self.b).status,
            Registration.Status.WAITLISTED,
        )

    def test_cancel_other_users_registration_forbidden(self):
        registration = services.register(self.a, self.event)
        self.client.force_login(self.b)
        r = self.client.post(reverse('registrations:cancel', args=[registration.pk]))
        self.assertEqual(r.status_code, 403)

    def test_ticket_page_and_qr(self):
        registration = services.register(self.a, self.event)
        code = registration.ticket.code
        self.client.force_login(self.a)
        r = self.client.get(reverse('registrations:ticket', args=[registration.pk]))
        self.assertEqual(r.status_code, 200)
        r = self.client.get(reverse('registrations:ticket_qr', args=[code]))
        self.assertEqual(r['Content-Type'], 'image/png')
        self.assertTrue(r.content.startswith(b'\x89PNG'))
        self.client.force_login(self.b)
        r = self.client.get(reverse('registrations:ticket_qr', args=[code]))
        self.assertEqual(r.status_code, 404)

    def test_check_in_view(self):
        registration = services.register(self.a, self.event)
        code = registration.ticket.code
        url = reverse('registrations:check_in', args=[self.event.slug])
        self.client.force_login(self.event.organizer)
        self.client.post(url, {'code': code})
        self.assertTrue(Ticket.objects.get(code=code).is_checked_in)
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(url).status_code, 403)


class ReviewViewTests(TestCase):
    def make_registration(self, event):
        return Registration.objects.create(
            user=make_user('a'), event=event, status=Registration.Status.CONFIRMED
        )

    def test_review_after_event_ended(self):
        registration = self.make_registration(make_event(starts_in_days=-2))
        self.client.force_login(registration.user)
        url = reverse('reviews:create', args=[registration.pk])
        self.client.post(url, {'rating': 5, 'comment': 'Great'})
        self.assertEqual(Review.objects.get().rating, 5)

    def test_review_not_allowed_before_end(self):
        registration = self.make_registration(make_event())
        self.client.force_login(registration.user)
        url = reverse('reviews:create', args=[registration.pk])
        self.client.post(url, {'rating': 5, 'comment': 'Too early'})
        self.assertEqual(Review.objects.count(), 0)