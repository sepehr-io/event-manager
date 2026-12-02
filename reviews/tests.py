
from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from events.factory import make_event, make_user
from registrations.models import Registration
from reviews.models import Review


class ReviewTests(TestCase):

    def test_confirmed_registration_can_review_ended_event(self):
        user = make_user('review_user')
        event = make_event(starts_in_days=-1)

        registration = Registration.objects.create(
            user=user,
            event=event,
            status=Registration.Status.CONFIRMED,
        )

        review = Review(
            registration=registration,
            rating=5,
            comment='Great event!',
        )

        review.full_clean()
        review.save()

        self.assertEqual(review.rating, 5)
        self.assertEqual(review.comment, 'Great event!')

    def test_cancelled_registration_cannot_review(self):
        user = make_user('cancelled_user')
        event = make_event(starts_in_days=-1)

        registration = Registration.objects.create(
            user=user,
            event=event,
            status=Registration.Status.CANCELLED,
        )

        review = Review(
            registration=registration,
            rating=4,
            comment='Good event',
        )

        with self.assertRaises(ValidationError):
            review.full_clean()

    def test_cannot_review_event_before_it_ends(self):
        user = make_user('future_event_user')
        event = make_event(starts_in_days=7)

        registration = Registration.objects.create(
            user=user,
            event=event,
            status=Registration.Status.CONFIRMED,
        )

        review = Review(
            registration=registration,
            rating=5,
            comment='Great event!',
        )

        with self.assertRaises(ValidationError):
            review.full_clean()

    def test_invalid_rating_is_rejected(self):
        user = make_user('invalid_rating_user')
        event = make_event(starts_in_days=-1)

        registration = Registration.objects.create(
            user=user,
            event=event,
            status=Registration.Status.CONFIRMED,
        )

        review = Review(
            registration=registration,
            rating=6,
            comment='Test',
        )

        with self.assertRaises(ValidationError):
            review.full_clean()

    def test_registration_cannot_have_two_reviews(self):
        user = make_user('duplicate_review_user')
        event = make_event(starts_in_days=-1)

        registration = Registration.objects.create(
            user=user,
            event=event,
            status=Registration.Status.CONFIRMED,
        )

        Review.objects.create(
            registration=registration,
            rating=5,
            comment='First review',
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Review.objects.create(
                    registration=registration,
                    rating=4,
                    comment='Second review',
                )
