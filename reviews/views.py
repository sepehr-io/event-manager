from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from registrations.models import Registration
from .forms import ReviewForm
from .models import Review


@login_required
def review_create(request, pk):
    registration = get_object_or_404(
        Registration.objects.select_related('event'), pk=pk, user=request.user
    )
    if hasattr(registration, 'review'):
        messages.info(request, 'You have already reviewed this event.')
        return redirect('registrations:mine')
    if (
        registration.status != Registration.Status.CONFIRMED
        or not registration.event.has_ended()
    ):
        messages.error(request, 'Review is not available for this registration.')
        return redirect('registrations:mine')

    # the instance already knows its registration, so Review.clean() can run
    form = ReviewForm(request.POST or None, instance=Review(registration=registration))
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Thank you for your review!')
        return redirect('registrations:mine')
    return render(
        request,
        'form_page.html',
        {
            'form': form,
            'title': f'Review: {registration.event.title}',
            'submit': 'Submit review',
        },
    )