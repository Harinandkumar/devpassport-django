import re
from urllib.parse import quote

import requests
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .models import (Application, Company, CompanyMember, Contribution, Membership, MentorRequest, Milestone,
                     MockInterview, Profile, Project, ReviewRequest, Shortlist, Task)

GH = {'User-Agent': 'DevPassport', 'Accept': 'application/vnd.github+json'}


def _gh_headers():
    import os
    h = dict(GH)
    tok = os.environ.get('GITHUB_TOKEN')
    if tok:
        h['Authorization'] = 'Bearer ' + tok
    return h


def _activity(events):
    days = {}
    for e in events:
        created = e.get('created_at')
        if not created:
            continue
        d = created[:10]
        n = len(e.get('payload', {}).get('commits', [])) if e.get('type') == 'PushEvent' else 1
        days[d] = days.get(d, 0) + (n or 1)
    out = []
    today = timezone.now().date()
    for i in range(83, -1, -1):
        d = (today - timezone.timedelta(days=i)).isoformat()
        out.append({'date': d, 'count': days.get(d, 0)})
    return out


def fetch_github(username):
    login = re.sub(r'^@', '', (username or '').strip())
    if not re.match(r'^[A-Za-z0-9-]{1,39}$', login):
        raise ValueError('That does not look like a GitHub username')
    try:
        u = requests.get('https://api.github.com/users/' + login, headers=_gh_headers(), timeout=15)
        if u.status_code == 404:
            raise ValueError('GitHub user not found')
        if u.status_code in (403, 429):
            raise requests.HTTPError('rate')
        u.raise_for_status()
        user = u.json()
        r = requests.get('https://api.github.com/users/%s/repos?per_page=100&sort=pushed' % login, headers=_gh_headers(), timeout=20)
        r.raise_for_status()
        repos = r.json()
        try:
            ev = requests.get('https://api.github.com/users/%s/events/public?per_page=100' % login, headers=_gh_headers(), timeout=20)
            events = ev.json() if ev.ok else []
        except Exception:
            events = []
        langs = {}
        for repo in repos:
            if repo.get('language'):
                langs[repo['language']] = langs.get(repo['language'], 0) + 1
        top = sorted([x for x in repos if not x.get('fork')], key=lambda x: -x.get('stargazers_count', 0))[:12]
        return {
            'login': user['login'], 'avatar_url': user.get('avatar_url'), 'name': user.get('name'), 'bio': user.get('bio'),
            'public_repos': user.get('public_repos', 0), 'followers': user.get('followers', 0),
            'totalStars': sum(x.get('stargazers_count', 0) for x in top),
            'languages': sorted([{'name': k, 'bytes': v} for k, v in langs.items()], key=lambda x: -x['bytes']),
            'repos': [{'name': x['name'], 'description': x.get('description'), 'html_url': x['html_url'], 'language': x.get('language'),
                       'stargazers_count': x.get('stargazers_count', 0), 'pushed_at': x.get('pushed_at')} for x in top],
            'activity': _activity(events), 'partial': False, 'fetched_at': timezone.now().isoformat(),
        }
    except requests.HTTPError as exc:
        if 'rate' not in str(exc):
            raise ValueError('GitHub returned an error')
        m = requests.get('https://ungh.cc/users/' + login, headers=GH, timeout=15)
        mr = requests.get('https://ungh.cc/users/%s/repos' % login, headers=GH, timeout=20)
        if not m.ok:
            raise ValueError('GitHub rate limit reached, try again in a few minutes')
        repos = sorted(mr.json().get('repos', []), key=lambda x: -x.get('stars', 0))[:12]
        return {
            'login': m.json()['user']['username'], 'avatar_url': m.json()['user'].get('avatar'), 'name': m.json()['user'].get('name'),
            'bio': None, 'public_repos': len(mr.json().get('repos', [])), 'followers': 0,
            'totalStars': sum(x.get('stars', 0) for x in repos), 'languages': [],
            'repos': [{'name': x['name'], 'description': x.get('description'), 'html_url': 'https://github.com/' + x['repo'],
                       'language': None, 'stargazers_count': x.get('stars', 0), 'pushed_at': x.get('pushedAt')} for x in repos],
            'activity': [], 'partial': True, 'fetched_at': timezone.now().isoformat(),
        }


def _unique_handle(base):
    handle = slugify(base)[:24] or 'dev'
    candidate, n = handle, 1
    while Profile.objects.filter(handle=candidate).exists():
        n += 1
        candidate = '%s%d' % (handle, n)
    return candidate


def home(request):
    devs = Profile.objects.select_related('user').order_by('id')[:6]
    stats = {'devs': Profile.objects.count(), 'projects': Project.objects.count(),
             'contribs': Contribution.objects.filter(verified=True).count()}
    return render(request, 'core/home.html', {'devs': devs, 'stats': stats})


def signup(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        headline = request.POST.get('headline', '').strip()
        if not name or '@' not in email or len(password) < 8:
            return redirect('/signup?error=' + quote('Fill your name, a valid email and a password of at least 8 characters.'))
        if User.objects.filter(email=email).exists():
            return redirect('/login?error=' + quote('That email already has an account. Log in instead.'))
        user = User.objects.create_user(username=email, email=email, password=password, first_name=name[:150])
        Profile.objects.create(user=user, handle=_unique_handle(name), headline=headline or 'Developer')
        login(request, user)
        return redirect('/import')
    return render(request, 'core/signup.html', {'error': request.GET.get('error')})


def login_view(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        user = authenticate(request, username=email, password=password)
        if user is None:
            return redirect('/login?error=' + quote('Email or password is wrong.'))
        login(request, user)
        return redirect('/dashboard')
    return render(request, 'core/login.html', {'error': request.GET.get('error')})


def logout_view(request):
    logout(request)
    return redirect('/')


@login_required
def dashboard(request):
    me = request.user.profile
    my_projects = Project.objects.filter(owner=request.user)
    my_apps = Application.objects.filter(user=request.user).select_related('project')
    incoming = Application.objects.filter(project__owner=request.user, status='pending').select_related('project', 'user', 'user__profile')
    contribs = Contribution.objects.filter(user=request.user).select_related('project')[:20]
    teams = Membership.objects.filter(user=request.user).exclude(project__owner=request.user).select_related('project')
    steps = [
        {'done': bool(me.headline and me.headline != 'Developer'), 'label': 'Add a headline so people know what you do', 'href': '/profile/edit'},
        {'done': bool(me.skills), 'label': 'List your skills', 'href': '/profile/edit'},
        {'done': bool(me.github_data), 'label': 'Import your GitHub to build the verified passport', 'href': '/import'},
        {'done': contribs.count() > 0, 'label': 'Log your first contribution', 'href': '/contributions'},
    ]
    done = sum(1 for s in steps if s['done'])
    return render(request, 'core/dashboard.html', {'me': me, 'my_projects': my_projects, 'my_apps': my_apps,
                                                   'incoming': incoming, 'contribs': contribs, 'teams': teams,
                                                   'steps': steps, 'done': done, 'saved': request.GET.get('saved')})


@login_required
def profile_edit(request):
    me = request.user.profile
    if request.method == 'POST':
        me.headline = request.POST.get('headline', '').strip()
        me.bio = request.POST.get('bio', '').strip()
        me.location = request.POST.get('location', '').strip()
        me.skills = [s.strip() for s in request.POST.get('skills', '').split(',') if s.strip()]
        me.links = {'github': request.POST.get('github', '').strip(), 'linkedin': request.POST.get('linkedin', '').strip(),
                    'website': request.POST.get('website', '').strip()}
        name = request.POST.get('name', '').strip()
        if name:
            request.user.first_name = name[:150]
            request.user.save()
        me.save()
        return redirect('/dashboard?saved=1')
    return render(request, 'core/profile_edit.html', {'me': me, 'links': me.links or {}})


@login_required
def import_github(request):
    me = request.user.profile
    if request.method == 'POST':
        try:
            data = fetch_github(request.POST.get('username', ''))
        except ValueError as exc:
            return redirect('/import?error=' + quote(str(exc)))
        me.github_username = data['login']
        me.github_data = data
        me.github_synced_at = timezone.now()
        me.save()
        return redirect('/p/%s?synced=1' % me.handle)
    return render(request, 'core/import.html', {'me': me, 'error': request.GET.get('error')})


def passport(request, handle):
    prof = get_object_or_404(Profile.objects.select_related('user'), handle=handle)
    gh = prof.github_data or None
    contribs = Contribution.objects.filter(user=prof.user).select_related('project')
    teams = Membership.objects.filter(user=prof.user).select_related('project')
    activity_total = sum(d['count'] for d in gh['activity']) if gh and gh.get('activity') else 0
    lang_total = sum(l['bytes'] for l in gh['languages']) if gh and gh.get('languages') else 1
    langs = []
    if gh and gh.get('languages'):
        langs = [{'name': l['name'], 'pct': round(l['bytes'] * 100 / lang_total)} for l in gh['languages'][:6]]
    weeks = []
    if gh and gh.get('activity'):
        act = gh['activity']
        weeks = [act[i:i + 7] for i in range(0, len(act), 7)]
    return render(request, 'core/passport.html', {'p': prof, 'gh': gh, 'contribs': contribs, 'teams': teams,
                                                  'activity_total': activity_total, 'langs': langs, 'weeks': weeks,
                                                  'verified_count': contribs.filter(verified=True).count(),
                                                  'synced': request.GET.get('synced')})


def projects(request):
    q = request.GET.get('skill', '').strip()
    qs = Project.objects.select_related('owner', 'owner__profile').annotate(
        applicant_count=Count('applications', distinct=True), member_count=Count('members', distinct=True))
    rows = list(qs)
    if q:
        rows = [p for p in rows if q.lower() in ' '.join(p.stack or []).lower() or q.lower() in ' '.join(p.roles_needed or []).lower()]
    return render(request, 'core/projects.html', {'projects': rows, 'skill': q})


@login_required
def project_new(request):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        summary = request.POST.get('summary', '').strip()
        if not title or not summary:
            return redirect('/projects/new?error=' + quote('Title and one-line summary are required.'))
        p = Project.objects.create(
            owner=request.user, title=title, summary=summary,
            description=request.POST.get('description', '').strip(),
            stack=[s.strip() for s in request.POST.get('stack', '').split(',') if s.strip()],
            roles_needed=[s.strip() for s in request.POST.get('roles', '').split(',') if s.strip()],
            repo_url=request.POST.get('repo_url', '').strip() or '')
        Membership.objects.get_or_create(project=p, user=request.user, defaults={'role': 'Lead'})
        return redirect('/projects/%d' % p.id)
    return render(request, 'core/project_new.html', {'error': request.GET.get('error')})


def project_detail(request, pk):
    p = get_object_or_404(Project.objects.select_related('owner', 'owner__profile'), pk=pk)
    members = Membership.objects.filter(project=p).select_related('user', 'user__profile')
    me = request.user.profile if request.user.is_authenticated else None
    is_owner = bool(me and p.owner_id == request.user.id)
    is_member = bool(me and members.filter(user=request.user).exists())
    mine = Application.objects.filter(project=p, user=request.user).first() if me else None
    apps = Application.objects.filter(project=p).select_related('user', 'user__profile') if is_owner else []
    return render(request, 'core/project_detail.html', {'p': p, 'members': members, 'me': me, 'is_owner': is_owner,
                                                        'is_member': is_member, 'mine': mine, 'apps': apps,
                                                        'applied': request.GET.get('applied')})


@login_required
@require_POST
def apply(request, pk):
    p = get_object_or_404(Project, pk=pk)
    if p.owner_id != request.user.id:
        Application.objects.update_or_create(project=p, user=request.user, defaults={'pitch': request.POST.get('pitch', '').strip()})
    return redirect('/projects/%d?applied=1' % p.id)


@login_required
@require_POST
def decide(request, pk):
    app_obj = get_object_or_404(Application.objects.select_related('project'), pk=pk)
    if app_obj.project.owner_id != request.user.id:
        return redirect('/dashboard')
    accepted = request.POST.get('decision') == 'accept'
    app_obj.status = 'accepted' if accepted else 'declined'
    app_obj.save()
    if accepted:
        Membership.objects.get_or_create(project=app_obj.project, user=app_obj.user, defaults={'role': 'Contributor'})
    return redirect('/dashboard')


@login_required
def contributions(request):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        if not title:
            return redirect('/contributions?error=' + quote('Give the contribution a title.'))
        url = request.POST.get('url', '').strip()
        verified = bool(re.match(r'^https://(www\.)?github\.com/.+/(pull|commit|issues)/', url))
        project_id = request.POST.get('project_id') or None
        Contribution.objects.create(user=request.user, title=title, description=request.POST.get('description', '').strip(),
                                    url=url, role=request.POST.get('role', '').strip(), verified=verified,
                                    source='github' if verified else 'manual',
                                    project=Project.objects.filter(pk=project_id).first() if project_id else None)
        return redirect('/contributions?saved=1')
    rows = Contribution.objects.filter(user=request.user).select_related('project')
    my_projects = Project.objects.filter(members__user=request.user).distinct()
    return render(request, 'core/contributions.html', {'rows': rows, 'my_projects': my_projects,
                                                       'saved': request.GET.get('saved'), 'error': request.GET.get('error')})


@login_required
def settings_view(request):
    if request.method == 'POST':
        current = request.POST.get('current', '')
        new = request.POST.get('next', '')
        confirm = request.POST.get('confirm', '')
        if not request.user.check_password(current):
            return redirect('/settings?error=' + quote('The current password is not right.'))
        if len(new) < 8:
            return redirect('/settings?error=' + quote('The new password needs at least 8 characters.'))
        if new != confirm:
            return redirect('/settings?error=' + quote('The two new passwords do not match.'))
        request.user.set_password(new)
        request.user.save()
        update_session_auth_hash(request, request.user)
        return redirect('/settings?saved=1')
    return render(request, 'core/settings.html', {'error': request.GET.get('error'), 'saved': request.GET.get('saved')})


COLUMNS = [('todo', 'To do'), ('in_progress', 'In progress'), ('review', 'In review'), ('done', 'Done')]


def _is_member(project, user):
    return Membership.objects.filter(project=project, user=user).exists()


def board(request, pk):
    p = get_object_or_404(Project, pk=pk)
    me = request.user.profile if request.user.is_authenticated else None
    members = Membership.objects.filter(project=p).select_related('user', 'user__profile')
    can_edit = bool(me and _is_member(p, request.user))
    tasks = Task.objects.filter(project=p).select_related('assignee')
    cols = []
    for key, label in COLUMNS:
        cols.append({'key': key, 'label': label, 'tasks': [t for t in tasks if t.status == key]})
    return render(request, 'core/board.html', {'p': p, 'cols': cols, 'can_edit': can_edit, 'members': members,
                                               'total': tasks.count()})


@login_required
@require_POST
def add_task(request, pk):
    p = get_object_or_404(Project, pk=pk)
    title = request.POST.get('title', '').strip()
    if title and _is_member(p, request.user):
        Task.objects.create(project=p, title=title, detail=request.POST.get('detail', '').strip())
    return redirect('/projects/%d/board' % p.id)


@login_required
@require_POST
def move_task(request, pk):
    t = get_object_or_404(Task.objects.select_related('project'), pk=pk)
    status = request.POST.get('status')
    if status in dict(COLUMNS) and _is_member(t.project, request.user):
        t.status = status
        t.save()
    return redirect('/projects/%d/board' % t.project_id)


@login_required
@require_POST
def claim_task(request, pk):
    t = get_object_or_404(Task.objects.select_related('project'), pk=pk)
    if _is_member(t.project, request.user):
        t.assignee = request.user
        t.save()
    return redirect('/projects/%d/board' % t.project_id)


ROLE_KEYWORDS = {
    'backend': ['python', 'django', 'flask', 'fastapi', 'node', 'nodejs', 'express', 'java', 'spring', 'go', 'php', 'laravel', 'sql', 'postgres', 'postgresql', 'mysql', 'mongodb', 'redis', 'api', 'rest'],
    'frontend': ['react', 'nextjs', 'next', 'javascript', 'typescript', 'html', 'css', 'tailwind', 'vue', 'angular', 'figma', 'accessibility', 'ui'],
    'fullstack': ['react', 'nextjs', 'javascript', 'typescript', 'node', 'python', 'django', 'sql', 'postgres', 'api'],
    'mobile': ['reactnative', 'flutter', 'android', 'kotlin', 'swift', 'ios', 'dart', 'firebase'],
    'ml': ['python', 'pytorch', 'tensorflow', 'nlp', 'pandas', 'numpy', 'sklearn', 'llm', 'data'],
    'data': ['python', 'sql', 'pandas', 'airflow', 'spark', 'postgres', 'etl'],
    'qa': ['testing', 'pytest', 'selenium', 'cypress', 'jest', 'qa', 'automation'],
    'design': ['figma', 'css', 'design', 'ui', 'ux'],
    'devops': ['docker', 'kubernetes', 'aws', 'cicd', 'terraform', 'linux'],
}


def expand_roles(roles):
    out = set()
    for r in roles or []:
        key = ''.join(ch for ch in (r or '').lower() if ch.isalnum())
        hit = False
        for k, words in ROLE_KEYWORDS.items():
            if k in key:
                out.update(words)
                hit = True
        if not hit:
            out.add(key)
    return out


def _norm(items):
    return set(''.join(ch for ch in (s or '').lower() if ch.isalnum() or ch in '+#.') for s in items)


@login_required
def match(request):
    me = request.user.profile
    gh = me.github_data or {}
    my_skills = [l['name'] for l in (gh.get('languages') or [])] + list(me.skills or [])
    mine = _norm(my_skills)
    ranked = []
    for p in Project.objects.exclude(owner=request.user).select_related('owner'):
        wanted = _norm(list(p.stack or []) + list(p.roles_needed or [])) | expand_roles(p.roles_needed)
        hits = sorted(mine.intersection(wanted))
        if hits:
            ranked.append({'p': p, 'hits': hits})
    ranked.sort(key=lambda r: -len(r['hits']))
    my_projects = Project.objects.filter(owner=request.user)
    needed = _norm([r for p in my_projects for r in (p.roles_needed or [])]) | expand_roles([r for p in my_projects for r in (p.roles_needed or [])])
    devs = []
    if needed:
        for prof in Profile.objects.exclude(user=request.user).select_related('user'):
            g = prof.github_data or {}
            skills = [l['name'] for l in (g.get('languages') or [])] + list(prof.skills or [])
            hits = sorted(needed.intersection(_norm(skills)))
            if hits:
                devs.append({'prof': prof, 'hits': hits})
        devs.sort(key=lambda d: -len(d['hits']))
    return render(request, 'core/match.html', {'me': me, 'my_skills': my_skills[:10], 'ranked': ranked[:6],
                                               'devs': devs[:6], 'my_projects': my_projects})


@login_required
def mentors(request):
    me = request.user.profile
    mentor_profiles = Profile.objects.filter(is_mentor=True).exclude(user=request.user).select_related('user')
    sent = MentorRequest.objects.filter(mentee=request.user).select_related('mentor', 'mentor__profile')
    incoming = MentorRequest.objects.filter(mentor=request.user).select_related('mentee', 'mentee__profile')
    return render(request, 'core/mentors.html', {'me': me, 'mentors': mentor_profiles, 'sent': sent, 'incoming': incoming,
                                                 'sent_ok': request.GET.get('sent')})


@login_required
@require_POST
def request_mentor(request, pk):
    mentor = get_object_or_404(User, pk=pk)
    topic = request.POST.get('topic', '').strip()
    message = request.POST.get('message', '').strip()
    if topic and mentor.id != request.user.id:
        MentorRequest.objects.create(mentor=mentor, mentee=request.user, topic=topic, message=message)
    return redirect('/mentors?sent=1')


@login_required
@require_POST
def answer_mentor(request, pk):
    req = get_object_or_404(MentorRequest, pk=pk, mentor=request.user)
    req.status = 'accepted' if request.POST.get('status') == 'accept' else 'declined'
    req.save()
    return redirect('/mentors')


@login_required
def reviews(request):
    open_reviews = ReviewRequest.objects.filter(status='open').exclude(user=request.user).select_related('user', 'user__profile')
    mine = ReviewRequest.objects.filter(user=request.user).select_related('reviewer')
    to_review = ReviewRequest.objects.filter(reviewer=request.user, status='claimed').select_related('user', 'user__profile')
    return render(request, 'core/reviews.html', {'open_reviews': open_reviews, 'mine': mine, 'to_review': to_review,
                                                 'posted': request.GET.get('posted'), 'done': request.GET.get('done'),
                                                 'error': request.GET.get('error')})


@login_required
@require_POST
def claim_review(request, pk):
    rr = get_object_or_404(ReviewRequest, pk=pk)
    if rr.user_id != request.user.id and rr.status == 'open':
        rr.reviewer = request.user
        rr.status = 'claimed'
        rr.save()
    return redirect('/reviews')


@login_required
@require_POST
def submit_review(request, pk):
    rr = get_object_or_404(ReviewRequest, pk=pk, reviewer=request.user)
    feedback = request.POST.get('feedback', '').strip()
    if feedback:
        rr.feedback = feedback
        rr.status = 'done'
        rr.save()
    return redirect('/reviews?done=1')


@login_required
def interviews(request):
    upcoming = MockInterview.objects.exclude(candidate=request.user).select_related('candidate', 'candidate__profile', 'interviewer')
    mine = MockInterview.objects.filter(candidate=request.user).select_related('interviewer')
    taking = MockInterview.objects.filter(interviewer=request.user, status='scheduled')
    return render(request, 'core/interviews.html', {'upcoming': upcoming, 'mine': mine, 'taking': taking,
                                                    'requested': request.GET.get('requested'), 'done': request.GET.get('done'),
                                                    'error': request.GET.get('error')})


@login_required
@require_POST
def request_interview(request):
    role = request.POST.get('role', '').strip()
    slot = request.POST.get('slot', '').strip()
    notes = request.POST.get('notes', '').strip()
    if not role:
        return redirect('/interviews?error=' + quote('Say which role the mock is for.'))
    parsed = None
    if slot:
        from django.utils.dateparse import parse_datetime
        parsed = parse_datetime(slot)
    MockInterview.objects.create(candidate=request.user, role=role, slot=parsed, notes=notes)
    return redirect('/interviews?requested=1')


@login_required
@require_POST
def take_interview(request, pk):
    iv = get_object_or_404(MockInterview, pk=pk)
    if iv.candidate_id != request.user.id and iv.status == 'requested':
        iv.interviewer = request.user
        iv.status = 'scheduled'
        iv.save()
    return redirect('/interviews')


@login_required
@require_POST
def interview_feedback(request, pk):
    iv = get_object_or_404(MockInterview, pk=pk, interviewer=request.user)
    feedback = request.POST.get('feedback', '').strip()
    if feedback:
        iv.feedback = feedback
        iv.status = 'done'
        iv.save()
    return redirect('/interviews?done=1')


@login_required
def recruiter(request):
    q = request.GET.get('q', '').strip()
    devs = Profile.objects.select_related('user').filter(is_demo=False) | Profile.objects.select_related('user').filter(is_demo=True)
    devs = list(Profile.objects.select_related('user').exclude(user=request.user))
    if q:
        needle = _norm([q])
        kept = []
        for p in devs:
            gh = p.github_data or {}
            pool = _norm(list(p.skills or []) + [l['name'] for l in (gh.get('languages') or [])] + [p.headline or ''])
            if needle & pool or q.lower() in (p.headline or '').lower() or q.lower() in ' '.join(p.skills or []).lower():
                kept.append(p)
        devs = kept
    shortlisted = {s.developer_id: s for s in Shortlist.objects.filter(recruiter=request.user)}
    return render(request, 'core/recruiter.html', {'devs': devs[:24], 'q': q, 'shortlisted': shortlisted,
                                                   'shortlist_count': len(shortlisted)})


@login_required
@require_POST
def shortlist_dev(request, pk):
    dev = get_object_or_404(User, pk=pk)
    if dev.id != request.user.id:
        Shortlist.objects.get_or_create(recruiter=request.user, developer=dev,
                                        defaults={'note': request.POST.get('note', '').strip()})
    return redirect('/recruiter')


@login_required
def company(request):
    mine = Company.objects.filter(owner=request.user)
    memberships = CompanyMember.objects.filter(user=request.user).select_related('company')
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if name:
            c = Company.objects.create(name=name, domain=request.POST.get('domain', '').strip(), owner=request.user)
            CompanyMember.objects.get_or_create(company=c, user=request.user, defaults={'role': 'Admin'})
            return redirect('/company')
    companies = list(mine) + [m.company for m in memberships if m.company not in list(mine)]
    rows = []
    for c in companies:
        rows.append({'company': c, 'members': CompanyMember.objects.filter(company=c).select_related('user', 'user__profile'),
                     'projects': Project.objects.filter(company=c), 'is_owner': c.owner_id == request.user.id})
    return render(request, 'core/company.html', {'rows': rows})


@login_required
@require_POST
def add_company_member(request, pk):
    c = get_object_or_404(Company, pk=pk)
    email = request.POST.get('email', '').strip().lower()
    user = User.objects.filter(email=email).first()
    if user and (c.owner_id == request.user.id or CompanyMember.objects.filter(company=c, user=request.user).exists()):
        CompanyMember.objects.get_or_create(company=c, user=user, defaults={'role': request.POST.get('role', 'Member').strip() or 'Member'})
    return redirect('/company')


@login_required
def paid(request):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        summary = request.POST.get('summary', '').strip()
        budget = request.POST.get('budget', '').strip()
        if title and summary:
            p = Project.objects.create(owner=request.user, title=title, summary=summary,
                                       description=request.POST.get('description', '').strip(),
                                       stack=[s.strip() for s in request.POST.get('stack', '').split(',') if s.strip()],
                                       roles_needed=[s.strip() for s in request.POST.get('roles', '').split(',') if s.strip()],
                                       is_paid=True, budget=int(budget) if budget.isdigit() else None)
            Membership.objects.get_or_create(project=p, user=request.user, defaults={'role': 'Lead'})
            return redirect('/paid')
    rows = Project.objects.filter(is_paid=True).select_related('owner', 'owner__profile').prefetch_related('milestones')
    return render(request, 'core/paid.html', {'rows': rows})


@login_required
@require_POST
def add_milestone(request, pk):
    p = get_object_or_404(Project, pk=pk)
    if p.owner_id == request.user.id:
        title = request.POST.get('title', '').strip()
        amount = request.POST.get('amount', '0').strip()
        if title:
            Milestone.objects.create(project=p, title=title, amount=int(amount) if amount.isdigit() else 0)
    return redirect('/paid')


@login_required
@require_POST
def mark_milestone(request, pk):
    m = get_object_or_404(Milestone.objects.select_related('project'), pk=pk)
    status = request.POST.get('status')
    if m.project.owner_id == request.user.id and status in ('pending', 'in_review', 'approved', 'paid'):
        m.status = status
        m.save()
    return redirect('/paid')
