from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Avg
from django.http import Http404
from django.views.decorators.http import require_POST
from accounts.decorators import organizer_required
from accounts.models import User
from registrations.models import Registration, Ticket
from reviews.models import Review
from .forms import DiscountCodeForm, EventForm
from .models import Category, Event


def _managed_event(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if request.user.role != User.Role.ADMIN and event.organizer_id != request.user.pk:
        raise PermissionDenied
    return event


def event_list(request):
    events = Event.objects.filter(status=Event.Status.PUBLISHED).select_related(
        'category', 'organizer'
    )
    q = request.GET.get('q', '').strip()
    cat = request.GET.get('category', '').strip()
    if q:
        events = events.filter(title__icontains=q)
    if cat:
        events = events.filter(category__slug=cat)
    page = Paginator(events, 9).get_page(request.GET.get('page'))
    return render(
        request,
        'events/event_list.html',
        {'page': page, 'categories': Category.objects.all(), 'q': q, 'cat': cat},
    )


def event_detail(request, slug):
    event = get_object_or_404(
        Event.objects.select_related('category', 'organizer'), slug=slug
    )
    user = request.user
    is_manager = user.is_authenticated and (
        user.pk == event.organizer_id or user.role == User.Role.ADMIN
    )
    if event.status == Event.Status.DRAFT and not is_manager:
        raise Http404
    registration = None
    if user.is_authenticated:
        registration = Registration.objects.filter(user=user, event=event).first()
    reviews = Review.objects.filter(registration__event=event).select_related(
        'registration__user'
    )
    return render(
        request,
        'events/event_detail.html',
        {
            'event': event,
            'seats_left': event.seats_left(),
            'is_manager': is_manager,
            'registration': registration,
            'can_register': event.is_open_for_registration(),
            'reviews': reviews[:10],
            'avg': reviews.aggregate(a=Avg('rating'))['a'],
        },
    )


@organizer_required
def event_create(request):
    form = EventForm(request.POST or None, request.FILES or None, organizer=request.user)
    if request.method == 'POST' and form.is_valid():
        event = form.save(commit=False)
        event.organizer = request.user
        event.save()
        messages.success(request, 'Event saved as a draft.')
        return redirect('events:detail', slug=event.slug)
    return render(
        request,
        'form_page.html',
        {'form': form, 'title': 'Create event', 'submit': 'Save draft'},
    )


@organizer_required
def event_edit(request, slug):
    event = _managed_event(request, slug)
    if event.status == Event.Status.CANCELLED:
        messages.error(request, 'A cancelled event cannot be edited.')
        return redirect('events:detail', slug=event.slug)
    form = EventForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Event updated.')
        return redirect('events:detail', slug=event.slug)
    return render(
        request,
        'form_page.html',
        {'form': form, 'title': f'Edit: {event.title}', 'submit': 'Save changes'},
    )


@organizer_required
@require_POST
def event_publish(request, slug):
    event = _managed_event(request, slug)
    try:
        event.publish()
        messages.success(request, 'Event published.')
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
    return redirect('events:detail', slug=event.slug)


@organizer_required
@require_POST
def event_cancel(request, slug):
    event = _managed_event(request, slug)
    try:
        event.cancel()
        messages.success(request, 'Event cancelled. New registrations are closed.')
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
    return redirect('events:detail', slug=event.slug)


@organizer_required
def my_events(request):
    events = Event.objects.filter(organizer=request.user).select_related('category')
    return render(request, 'events/my_events.html', {'events': events})


@organizer_required
def event_codes(request, slug):
    event = _managed_event(request, slug)
    form = DiscountCodeForm(request.POST or None, event=event)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Discount code created.')
        return redirect('events:codes', slug=event.slug)
    return render(
        request,
        'events/event_codes.html',
        {'event': event, 'form': form, 'codes': event.discount_codes.all()},
    )


@organizer_required
def event_report(request, slug):
    event = _managed_event(request, slug)
    regs = Registration.objects.filter(event=event)
    stats = {
        'confirmed': regs.filter(status=Registration.Status.CONFIRMED).count(),
        'waitlisted': regs.filter(status=Registration.Status.WAITLISTED).count(),
        'checked_in': Ticket.objects.filter(
            registration__event=event, checked_in_at__isnull=False
        ).count(),
        'avg_rating': Review.objects.filter(registration__event=event).aggregate(
            a=Avg('rating')
        )['a'],
    }
    attendees = (
        regs.exclude(status=Registration.Status.CANCELLED)
        .select_related('user', 'ticket')
        .order_by('status', 'created_at')
    )
    return render(
        request,
        'events/event_report.html',
        {'event': event, 'stats': stats, 'attendees': attendees},
    )