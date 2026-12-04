from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.views.decorators.http import require_POST
from .forms import ProfileForm, SignUpForm


def signup(request):
    if request.user.is_authenticated:
        return redirect('events:list')
    form = SignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Account created. Please log in.')
        return redirect('accounts:login')
    return render(
        request,
        'form_page.html',
        {
            'form': form,
            'title': 'Sign up',
            'submit': 'Create account',
            'footer_link': {
                'url': reverse('accounts:login'),
                'text': 'Already have an account? Log in',
            },
        },
    )


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Profile updated.')
        return redirect('accounts:profile')
    return render(
        request,
        'form_page.html',
        {
            'form': form,
            'title': 'My profile',
            'submit': 'Save',
            'extra_template': 'accounts/_upgrade.html',
        },
    )


@login_required
@require_POST
def become_organizer(request):
    try:
        request.user.upgrade_to_organizer()
        messages.success(request, 'You are now an organizer.')
    except ValidationError as exc:
        messages.error(request, ' '.join(exc.messages))
    return redirect('accounts:profile')