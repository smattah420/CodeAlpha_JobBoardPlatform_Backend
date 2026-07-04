from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import EmployerProfile, CandidateProfile, JobListing, JobApplication, Resume, Notification

User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'role')

class EmployerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployerProfile
        fields = ('company_name', 'company_website', 'company_description', 'created_at')

class CandidateProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateProfile
        fields = ('skills', 'experience_years', 'education', 'bio', 'created_at')

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    role = serializers.ChoiceField(choices=[User.Role.EMPLOYER, User.Role.CANDIDATE])
    
    # Optional fields for profile creation
    company_name = serializers.CharField(required=False, write_only=True, allow_blank=True)
    company_website = serializers.URLField(required=False, write_only=True, allow_blank=True)
    company_description = serializers.CharField(required=False, write_only=True, allow_blank=True)
    
    skills = serializers.CharField(required=False, write_only=True, allow_blank=True)
    experience_years = serializers.IntegerField(required=False, write_only=True, default=0)
    education = serializers.CharField(required=False, write_only=True, allow_blank=True)
    bio = serializers.CharField(required=False, write_only=True, allow_blank=True)

    class Meta:
        model = User
        fields = ('id', 'username', 'password', 'email', 'role', 
                  'company_name', 'company_website', 'company_description',
                  'skills', 'experience_years', 'education', 'bio')

    def create(self, validated_data):
        # Extract profile fields
        company_name = validated_data.pop('company_name', '')
        company_website = validated_data.pop('company_website', '')
        company_description = validated_data.pop('company_description', '')
        
        skills = validated_data.pop('skills', '')
        experience_years = validated_data.pop('experience_years', 0)
        education = validated_data.pop('education', '')
        bio = validated_data.pop('bio', '')

        # Create user
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data.get('email', ''),
            password=validated_data['password'],
            role=validated_data['role']
        )
        
        # Profile is created via signals, now we update profile fields
        if user.role == User.Role.EMPLOYER:
            profile = user.employer_profile
            profile.company_name = company_name
            profile.company_website = company_website
            profile.company_description = company_description
            profile.save()
        elif user.role == User.Role.CANDIDATE:
            profile = user.candidate_profile
            profile.skills = skills
            profile.experience_years = experience_years
            profile.education = education
            profile.bio = bio
            profile.save()

        return user

class JobListingSerializer(serializers.ModelSerializer):
    employer_company = serializers.CharField(source='employer.employer_profile.company_name', read_only=True)
    employer_username = serializers.CharField(source='employer.username', read_only=True)

    class Meta:
        model = JobListing
        fields = (
            'id', 'employer', 'employer_company', 'employer_username',
            'title', 'description', 'requirements', 'location', 
            'job_type', 'salary_min', 'salary_max', 'is_active', 
            'created_at', 'updated_at'
        )
        read_only_fields = ('employer',)

class ResumeSerializer(serializers.ModelSerializer):
    candidate_username = serializers.CharField(source='candidate.username', read_only=True)

    class Meta:
        model = Resume
        fields = ('id', 'candidate', 'candidate_username', 'title', 'resume_file', 'uploaded_at')
        read_only_fields = ('candidate',)

class JobApplicationSerializer(serializers.ModelSerializer):
    candidate_username = serializers.CharField(source='candidate.username', read_only=True)
    job_title = serializers.CharField(source='job_listing.title', read_only=True)
    company_name = serializers.CharField(source='job_listing.employer.employer_profile.company_name', read_only=True)
    resume_title = serializers.CharField(source='resume.title', read_only=True)
    resume_file_url = serializers.SerializerMethodField()

    class Meta:
        model = JobApplication
        fields = (
            'id', 'job_listing', 'job_title', 'company_name', 
            'candidate', 'candidate_username', 'resume', 'resume_title', 
            'resume_file_url', 'cover_letter', 'status', 'applied_at'
        )
        read_only_fields = ('candidate', 'status')

    def get_resume_file_url(self, obj):
        if obj.resume and obj.resume.resume_file:
            return obj.resume.resume_file.url
        return None

    def validate(self, data):
        user = self.context['request'].user
        job_listing = data.get('job_listing')
        resume = data.get('resume')

        # Verify candidate is applying (not employer)
        if user.role != User.Role.CANDIDATE:
            raise serializers.ValidationError("Only candidates can apply for jobs.")

        # Verify resume belongs to candidate
        if resume and resume.candidate != user:
            raise serializers.ValidationError("You must apply using one of your own uploaded resumes.")

        # Check if already applied
        if JobApplication.objects.filter(job_listing=job_listing, candidate=user).exists():
            raise serializers.ValidationError("You have already applied for this job.")

        # Check if job listing is active
        if not job_listing.is_active:
            raise serializers.ValidationError("This job listing is no longer active.")

        return data

class JobApplicationStatusUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobApplication
        fields = ('status',)

    def validate_status(self, value):
        if value not in JobApplication.ApplicationStatus.values:
            raise serializers.ValidationError("Invalid application status.")
        return value

class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ('id', 'recipient', 'message', 'is_read', 'created_at')
        read_only_fields = ('recipient', 'message', 'created_at')
