import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import (Application, Company, CompanyMember, Contribution, Membership, MentorRequest, Milestone,
                         MockInterview, Profile, Project, ReviewRequest, Shortlist, Task)


def activity(seed, base):
    out = []
    today = timezone.now().date()
    for i in range(83, -1, -1):
        w = (i * 7 + seed * 13) % 11
        count = 0 if w > 6 else (w % 5) + (base % 3)
        out.append({'date': (today - timedelta(days=i)).isoformat(), 'count': count})
    return out


def gh(login, repos, langs):
    return {'login': login, 'avatar_url': None, 'name': login.title(), 'bio': None, 'public_repos': len(repos),
            'followers': 40 + len(repos) * 11, 'totalStars': sum(r['stargazers_count'] for r in repos),
            'languages': langs, 'repos': repos, 'activity': activity(len(repos), sum(r['stargazers_count'] for r in repos)),
            'partial': False, 'fetched_at': timezone.now().isoformat()}


def repo(name, desc, lang, stars, days):
    return {'name': name, 'description': desc, 'html_url': 'https://github.com/demo/' + name, 'language': lang,
            'stargazers_count': stars, 'pushed_at': (timezone.now() - timedelta(days=days)).isoformat()}


DEMO = [
    ('aarav', 'Aarav Mehta', 'Full-stack developer, React + Node', 'Pune, IN', ['React', 'Node.js', 'TypeScript', 'PostgreSQL'], True,
     gh('aaravmehta', [repo('kanban-lite', 'Minimal kanban board with realtime sync', 'TypeScript', 128, 3), repo('pg-migrate', 'Tiny migration runner for Postgres', 'JavaScript', 64, 11)], [{'name': 'TypeScript', 'bytes': 120}, {'name': 'JavaScript', 'bytes': 80}])),
    ('ishita', 'Ishita Rao', 'Backend engineer, Python and data pipelines', 'Bengaluru, IN', ['Python', 'FastAPI', 'PostgreSQL', 'Airflow'], True,
     gh('ishitar', [repo('etl-kit', 'Composable ETL helpers for small teams', 'Python', 210, 1), repo('fastapi-auth', 'Auth starter with refresh tokens', 'Python', 96, 9)], [{'name': 'Python', 'bytes': 210}, {'name': 'SQL', 'bytes': 40}])),
    ('kabir', 'Kabir Nair', 'Frontend developer, design systems', 'Kochi, IN', ['React', 'CSS', 'Figma', 'Accessibility'], False,
     gh('kabirn', [repo('ui-primitives', 'Accessible React primitives, no dependencies', 'JavaScript', 340, 2)], [{'name': 'JavaScript', 'bytes': 90}, {'name': 'CSS', 'bytes': 70}])),
    ('sneha', 'Sneha Kulkarni', 'ML engineer, NLP and retrieval', 'Hyderabad, IN', ['Python', 'PyTorch', 'NLP'], True,
     gh('snehak', [repo('rag-mini', 'Retrieval augmented search in 300 lines', 'Python', 402, 4)], [{'name': 'Python', 'bytes': 180}])),
    ('rohan', 'Rohan Das', 'Mobile developer, React Native', 'Kolkata, IN', ['React Native', 'TypeScript', 'Firebase'], False,
     gh('rohandas', [repo('rideshare-ui', 'Ride booking UI kit for React Native', 'TypeScript', 52, 6)], [{'name': 'TypeScript', 'bytes': 88}])),
    ('meera', 'Meera Iyer', 'Final-year CS student, open source contributor', 'Chennai, IN', ['C++', 'Python', 'DSA'], False,
     gh('meeraiyer', [repo('algo-notes', 'DSA notes and solutions', 'C++', 23, 5), repo('tiny-shell', 'A shell in 500 lines of C', 'C', 64, 19)], [{'name': 'C++', 'bytes': 70}, {'name': 'C', 'bytes': 45}])),
]

PROJECTS = [
    ('aarav', 'CampusHire', 'Placement portal where students track drives, rounds and offers.', ['Next.js', 'PostgreSQL', 'TypeScript'], ['Frontend developer', 'Backend developer']),
    ('ishita', 'OpenLedger', 'Split expenses with friends and settle in one click.', ['FastAPI', 'PostgreSQL', 'React'], ['Frontend developer', 'QA']),
    ('sneha', 'AgriSense', 'Crop advisory from soil and weather signals, offline first.', ['Python', 'FastAPI', 'React Native'], ['Mobile developer', 'ML engineer']),
    ('kabir', 'DevNotes', 'Markdown knowledge base with backlinks and full text search.', ['Next.js', 'PostgreSQL'], ['Backend developer', 'Designer']),
    ('rohan', 'RouteMate', 'Carpool matching for daily office commutes.', ['React Native', 'Node.js'], ['Backend developer']),
]

CONTRIBS = [
    ('meera', 'CampusHire', 'Built the offer tracking page', 'Offer comparison table with filters and CSV export.', 'https://github.com/aaravmehta/campus-hire/pull/42', 'Frontend developer'),
    ('rohan', 'OpenLedger', 'Added settle-up flow', 'Minimum set of transfers to settle a group.', 'https://github.com/ishitar/openledger/pull/18', 'Backend developer'),
    ('kabir', 'AgriSense', 'Offline cache for advisories', 'Caches the last advisory per farm.', 'https://github.com/snehak/agrisense/pull/7', 'Mobile developer'),
    ('meera', 'DevNotes', 'Full text search with ranking', 'Postgres tsvector search with snippets.', 'https://github.com/kabirn/devnotes/pull/11', 'Backend developer'),
]


class Command(BaseCommand):
    help = 'Seed demo developers, projects, contributions and tasks (idempotent).'

    def handle(self, *args, **options):
        users = {}
        for handle, name, headline, loc, skills, mentor, ghdata in DEMO:
            email = '%s@demo.devpassport.app' % handle
            user, created = User.objects.get_or_create(username=email, defaults={'email': email, 'first_name': name})
            if created:
                user.set_unusable_password()
                user.save()
            Profile.objects.update_or_create(user=user, defaults={
                'handle': handle, 'headline': headline, 'location': loc, 'skills': skills, 'is_demo': True,
                'is_mentor': mentor, 'github_username': ghdata['login'], 'github_data': ghdata,
                'github_synced_at': timezone.now(), 'links': {'github': 'https://github.com/' + ghdata['login']}})
            users[handle] = user
        projects = {}
        for owner, title, summary, stack, roles in PROJECTS:
            p, _ = Project.objects.get_or_create(title=title, defaults={
                'owner': users[owner], 'summary': summary, 'stack': stack, 'roles_needed': roles, 'is_demo': True,
                'description': summary + ' Built in the open, contributions welcome. Weekly sync on Saturdays, issues labelled good-first-issue.'})
            projects[title] = p
            Membership.objects.get_or_create(project=p, user=users[owner], defaults={'role': 'Lead'})
        for handle, proj, title, desc, url, role in CONTRIBS:
            Contribution.objects.get_or_create(user=users[handle], title=title, defaults={
                'project': projects[proj], 'description': desc, 'url': url, 'role': role, 'verified': True, 'source': 'github'})
        TASKS = {
            'CampusHire': [('Drive listing page', 'List of drives with filters by role and CGPA.', 'todo'),
                           ('Offer comparison table', 'Side by side offers with CSV export.', 'in_progress'),
                           ('Student profile form', 'Basic details and resume link.', 'done')],
            'OpenLedger': [('Settle up algorithm', 'Minimum set of transfers.', 'in_progress'), ('Group invite link', 'Shareable join link with expiry.', 'todo')],
            'AgriSense': [('Offline advisory cache', 'Store the last advisory per farm.', 'review'), ('Soil data import', 'CSV import for soil tests.', 'todo')],
            'DevNotes': [('Backlink graph', 'Show notes linking to this note.', 'todo'), ('Full text search', 'Postgres tsvector search.', 'done')],
            'RouteMate': [('Route matching', 'Match riders who share a route.', 'todo')],
        }
        for title, rows in TASKS.items():
            proj = projects.get(title)
            if not proj:
                continue
            for t_title, detail, status in rows:
                Task.objects.get_or_create(project=proj, title=t_title, defaults={'detail': detail, 'status': status})
        if 'aarav' in users and 'meera' in users:
            ReviewRequest.objects.get_or_create(title='Review my Postgres search query', defaults={
                'user': users['meera'], 'link': 'https://github.com/kabirn/devnotes/pull/11',
                'description': 'tsvector search with ranking, worried about index usage on larger tables.'})
            done_review, _ = ReviewRequest.objects.get_or_create(title='Settle-up flow review', defaults={
                'user': users['rohan'], 'link': 'https://github.com/ishitar/openledger/pull/18',
                'description': 'Minimum transfer calculation.', 'reviewer': users['ishita'], 'status': 'done',
                'feedback': 'Logic is right. Add a test for the three person cycle and guard against negative balances.'})
            MockInterview.objects.get_or_create(role='Backend developer (fresher)', candidate=users['meera'], defaults={
                'interviewer': users['aarav'], 'slot': timezone.now() + timedelta(days=3), 'status': 'scheduled',
                'notes': 'Focus on DBMS and one DSA round.'})
            MockInterview.objects.get_or_create(role='Mobile developer', candidate=users['rohan'], defaults={
                'slot': timezone.now() + timedelta(days=5), 'notes': 'React Native deep dive, 45 minutes.'})
            MentorRequest.objects.get_or_create(topic='Which project should I build next?', mentee=users['meera'], defaults={
                'mentor': users['aarav'], 'status': 'accepted',
                'message': 'I want something that shows backend depth, not another CRUD app.'})
        if 'aarav' in users and 'kabir' in users:
            comp, _ = Company.objects.get_or_create(name='Samastipur Labs', defaults={'owner': users['aarav'], 'domain': 'samastipurlabs.in'})
            CompanyMember.objects.get_or_create(company=comp, user=users['aarav'], defaults={'role': 'Admin'})
            CompanyMember.objects.get_or_create(company=comp, user=users['kabir'], defaults={'role': 'Design'})
            paid, created = Project.objects.get_or_create(title='Payment gateway integration', defaults={
                'owner': users['aarav'], 'summary': 'Razorpay checkout plus webhooks for the campus portal.',
                'description': 'Wire checkout, verify signatures, handle refunds and a retry path.',
                'stack': ['Django', 'PostgreSQL'], 'roles_needed': ['Backend developer'],
                'is_paid': True, 'budget': 15000, 'company': comp, 'is_demo': True})
            Milestone.objects.get_or_create(project=paid, title='Checkout live', defaults={'amount': 6000, 'status': 'paid'})
            Milestone.objects.get_or_create(project=paid, title='Webhooks and refunds', defaults={'amount': 6000, 'status': 'in_review'})
            Milestone.objects.get_or_create(project=paid, title='Handover and docs', defaults={'amount': 3000, 'status': 'pending'})
            Shortlist.objects.get_or_create(recruiter=users['ishita'], developer=users['meera'], defaults={'note': 'Strong SQL, good writeup.'})
        self.stdout.write(self.style.SUCCESS('seeded %d demo developers, %d projects' % (len(users), len(projects))))
