from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db.models import Count
from django.utils.html import format_html
from .models import User, EmployerProfile, CandidateProfile, JobListing, JobApplication, Resume, Notification

# Custom inline profile views in User admin
class EmployerProfileInline(admin.StackedInline):
    model = EmployerProfile
    can_delete = False
    verbose_name_plural = 'Employer Profile'
    fields = ('company_name', 'company_website', 'company_description')

class CandidateProfileInline(admin.StackedInline):
    model = CandidateProfile
    can_delete = False
    verbose_name_plural = 'Candidate Profile'
    fields = ('skills', 'experience_years', 'education', 'bio')

class CustomUserAdmin(UserAdmin):
    inlines = (EmployerProfileInline, CandidateProfileInline)
    list_display = ('username', 'email', 'role', 'is_staff', 'is_active', 'date_joined')
    list_filter = ('role', 'is_staff', 'is_active')
    search_fields = ('username', 'email')
    ordering = ('-date_joined',)
    fieldsets = UserAdmin.fieldsets + (
        ('Custom Role Settings', {'fields': ('role',)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Custom Role Settings', {'fields': ('role',)}),
    )

class JobListingAdmin(admin.ModelAdmin):
    list_display = ('title', 'employer_company', 'location', 'job_type', 'salary_range', 'is_active', 'created_at')
    list_filter = ('job_type', 'is_active', 'location', 'created_at')
    search_fields = ('title', 'description', 'employer__username', 'employer__employer_profile__company_name')
    ordering = ('-created_at',)
    raw_id_fields = ('employer',)

    def employer_company(self, obj):
        return obj.employer.employer_profile.company_name or obj.employer.username
    employer_company.short_description = 'Company'

    def salary_range(self, obj):
        if obj.salary_min and obj.salary_max:
            return f"${obj.salary_min:,.2f} - ${obj.salary_max:,.2f}"
        elif obj.salary_min:
            return f"From ${obj.salary_min:,.2f}"
        elif obj.salary_max:
            return f"Up to ${obj.salary_max:,.2f}"
        return "Not Specified"
    salary_range.short_description = 'Salary'

class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ('candidate_user', 'job_listing_title', 'employer_company', 'status', 'applied_at')
    list_filter = ('status', 'applied_at')
    search_fields = ('candidate__username', 'job_listing__title', 'job_listing__employer__employer_profile__company_name')
    ordering = ('-applied_at',)
    raw_id_fields = ('candidate', 'job_listing', 'resume')

    def candidate_user(self, obj):
        return obj.candidate.username
    candidate_user.short_description = 'Candidate'

    def job_listing_title(self, obj):
        return obj.job_listing.title
    job_listing_title.short_description = 'Job Title'

    def employer_company(self, obj):
        return obj.job_listing.employer.employer_profile.company_name or obj.job_listing.employer.username
    employer_company.short_description = 'Company'

class ResumeAdmin(admin.ModelAdmin):
    list_display = ('title', 'candidate_user', 'uploaded_at', 'download_link')
    search_fields = ('title', 'candidate__username')
    ordering = ('-uploaded_at',)
    raw_id_fields = ('candidate',)

    def candidate_user(self, obj):
        return obj.candidate.username
    candidate_user.short_description = 'Candidate'

    def download_link(self, obj):
        if obj.resume_file:
            return format_html('<a href="{}" target="_blank" style="font-weight: bold; color: #2a5298;">Download File</a>', obj.resume_file.url)
        return "No File Uploaded"
    download_link.short_description = 'Download Link'

class NotificationAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'message_snippet', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')
    search_fields = ('recipient__username', 'message')
    ordering = ('-created_at',)
    raw_id_fields = ('recipient',)

    def message_snippet(self, obj):
        return obj.message[:60] + '...' if len(obj.message) > 60 else obj.message
    message_snippet.short_description = 'Message Preview'

# Custom admin site to provide dashboard variables
class JobBoardAdminSite(admin.AdminSite):
    site_header = 'Job Board Platform Admin Portal'
    site_title = 'Job Board Admin'
    index_title = 'Recruitment Metrics & System Management'

    def index(self, request, extra_context=None):
        extra_context = extra_context or {}
        
        # Aggregate dashboard counts
        extra_context['total_users'] = User.objects.count()
        extra_context['total_employers'] = User.objects.filter(role=User.Role.EMPLOYER).count()
        extra_context['total_candidates'] = User.objects.filter(role=User.Role.CANDIDATE).count()
        
        extra_context['total_jobs'] = JobListing.objects.count()
        extra_context['active_jobs'] = JobListing.objects.filter(is_active=True).count()
        extra_context['total_applications'] = JobApplication.objects.count()
        
        # Breakdown status stats
        app_stats = JobApplication.objects.values('status').annotate(count=Count('status'))
        stats_dict = {item['status']: item['count'] for item in app_stats}
        extra_context['app_stats'] = stats_dict
        
        return super().index(request, extra_context)

admin_site = JobBoardAdminSite(name='job_board_admin')

# Registering models to custom admin_site
admin_site.register(User, CustomUserAdmin)
admin_site.register(JobListing, JobListingAdmin)
admin_site.register(JobApplication, JobApplicationAdmin)
admin_site.register(Resume, ResumeAdmin)
admin_site.register(Notification, NotificationAdmin)

