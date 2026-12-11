from django.contrib.auth.models import User
from django.db import models


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    handle = models.SlugField(unique=True)
    headline = models.CharField(max_length=160, blank=True)
    bio = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    skills = models.JSONField(default=list, blank=True)
    links = models.JSONField(default=dict, blank=True)
    github_username = models.CharField(max_length=60, blank=True)
    github_data = models.JSONField(null=True, blank=True)
    github_synced_at = models.DateTimeField(null=True, blank=True)
    is_demo = models.BooleanField(default=False)
    is_mentor = models.BooleanField(default=False)
    is_recruiter = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.handle


class Project(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='projects')
    title = models.CharField(max_length=140)
    summary = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    stack = models.JSONField(default=list, blank=True)
    roles_needed = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, default='open')
    repo_url = models.URLField(blank=True)
    is_paid = models.BooleanField(default=False)
    budget = models.IntegerField(null=True, blank=True)
    company = models.ForeignKey('Company', null=True, blank=True, on_delete=models.SET_NULL, related_name='projects')
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Application(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='applications')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='applications')
    pitch = models.TextField(blank=True)
    status = models.CharField(max_length=20, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('project', 'user')
        ordering = ['-created_at']


class Membership(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='memberships')
    role = models.CharField(max_length=80, default='Contributor')
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('project', 'user')


class Contribution(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='contributions')
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    url = models.URLField(blank=True)
    role = models.CharField(max_length=80, blank=True)
    verified = models.BooleanField(default=False)
    source = models.CharField(max_length=20, default='manual')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Task(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='tasks')
    title = models.CharField(max_length=160)
    detail = models.TextField(blank=True)
    status = models.CharField(max_length=20, default='todo')
    assignee = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='tasks')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']


class MentorRequest(models.Model):
    mentor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mentor_requests')
    mentee = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mentee_requests')
    topic = models.CharField(max_length=160)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ReviewRequest(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='review_requests')
    title = models.CharField(max_length=160)
    link = models.URLField(blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, default='open')
    reviewer = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='reviews_done')
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class MockInterview(models.Model):
    candidate = models.ForeignKey(User, on_delete=models.CASCADE, related_name='interviews')
    interviewer = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='interviews_taken')
    role = models.CharField(max_length=120)
    slot = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, default='requested')
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Company(models.Model):
    name = models.CharField(max_length=140)
    domain = models.CharField(max_length=120, blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='companies')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class CompanyMember(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='company_memberships')
    role = models.CharField(max_length=60, default='Member')

    class Meta:
        unique_together = ('company', 'user')


class Shortlist(models.Model):
    recruiter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='shortlists')
    developer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='shortlisted_by')
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('recruiter', 'developer')
        ordering = ['-created_at']


class Milestone(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='milestones')
    title = models.CharField(max_length=160)
    amount = models.IntegerField(default=0)
    status = models.CharField(max_length=20, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
