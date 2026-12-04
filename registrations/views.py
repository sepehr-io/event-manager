from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import organizer_required
from events.models import Event

from . import services
from .models import Registration, Ticket


@login_required
@require_POST
def register_view(request, slug):
    event = get_object_or_404(Event, slug=slug)
    try:
        registration = services.register(request.user, event, request.POST.get('code'))
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
    else:
        if registration.status == Registration.Status.CONFIRMED:
            messages.success(request, 'You are registered. Your ticket is ready.')
        else:
            messages.info(request, 'The event is full. You are on the waitlist.')
    return redirect('events:detail', slug=slug)


@login_required
@require_POST
def cancel_view(request, pk):
    registration = get_object_or_404(Registration, pk=pk)
    try:
        services.cancel(registration, actor=request.user)
        messages.success(request, 'Registration cancelled.')
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
    return redirect('registrations:mine')


@login_required
def my_registrations(request):
    registrations = (
        Registration.objects.filter(user=request.user)
        .select_related('event', 'ticket', 'review')
        .order_by('-created_at')
    )
    return render(
        request,
        'registrations/my_registrations.html',
        {'registrations': registrations, 'now': timezone.now()},
    )


@login_required
def ticket_view(request, pk):
    registration = get_object_or_404(
        Registration.objects.select_related('event'), pk=pk, user=request.user
    )
    ticket = getattr(registration, 'ticket', None)
    if registration.status != Registration.Status.CONFIRMED or ticket is None:
        messages.error(request, 'There is no ticket for this registration.')
        return redirect('registrations:mine')
    return render(
        request,
        'registrations/ticket.html',
        {'registration': registration, 'ticket': ticket},
    )


@login_required
def ticket_qr(request, code):
    ticket = get_object_or_404(Ticket, code=code, registration__user=request.user)
    return HttpResponse(ticket.qr_png(), content_type='image/png')


@organizer_required
def check_in_view(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if request.method == 'POST':
        try:
            ticket = services.check_in(request.POST.get('code'), event, request.user)
            messages.success(
                request, f'Entry confirmed: {ticket.registration.user.username}'
            )
        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
        return redirect('registrations:check_in', slug=slug)
    return render(request, 'registrations/check_in.html', {'event': event})