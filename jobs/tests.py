from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from .models import JobListing, Resume, JobApplication, Notification

User = get_user_model()

class JobBoardAPITests(APITestCase):

    def setUp(self):
        # Create employers
        self.employer_user = User.objects.create_user(
            username='google_recruiter',
            email='recruiter@google.com',
            password='Password123!',
            role=User.Role.EMPLOYER
        )
        # Verify signal created profiles
        self.employer_profile = self.employer_user.employer_profile
        self.employer_profile.company_name = 'Google LLC'
        self.employer_profile.save()

        self.other_employer = User.objects.create_user(
            username='meta_recruiter',
            email='recruiter@meta.com',
            password='Password123!',
            role=User.Role.EMPLOYER
        )
        self.other_employer.employer_profile.company_name = 'Meta Inc'
        self.other_employer.employer_profile.save()

        # Create candidates
        self.candidate_user = User.objects.create_user(
            username='john_dev',
            email='john@dev.com',
            password='Password123!',
            role=User.Role.CANDIDATE
        )
        self.candidate_profile = self.candidate_user.candidate_profile
        self.candidate_profile.skills = 'Python, Django, Django REST Framework'
        self.candidate_profile.experience_years = 3
        self.candidate_profile.save()

        self.other_candidate = User.objects.create_user(
            username='jane_dev',
            email='jane@dev.com',
            password='Password123!',
            role=User.Role.CANDIDATE
        )

        # Create jobs
        self.job1 = JobListing.objects.create(
            employer=self.employer_user,
            title='Backend Django Engineer',
            description='We are looking for a backend Django developer.',
            requirements='3+ years Python experience',
            location='Remote',
            job_type=JobListing.JobType.REMOTE,
            salary_min=100000,
            salary_max=130000,
            is_active=True
        )

        self.job2 = JobListing.objects.create(
            employer=self.other_employer,
            title='Frontend React Developer',
            description='Looking for a React developer.',
            requirements='2+ years Javascript experience',
            location='New York',
            job_type=JobListing.JobType.FULL_TIME,
            salary_min=90000,
            salary_max=110000,
            is_active=True
        )

        # Create tokens for API Auth
        from rest_framework.authtoken.models import Token
        Token.objects.create(user=self.employer_user)
        Token.objects.create(user=self.other_employer)
        Token.objects.create(user=self.candidate_user)
        Token.objects.create(user=self.other_candidate)

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.employer_user.auth_token.key}')
        self.client.credentials() # reset to default

    # 1. Registration & Authentication
    def test_user_registration(self):
        url = reverse('register')
        data = {
            'username': 'amazon_recruiter',
            'email': 'recruiter@amazon.com',
            'password': 'StrongPassword123!',
            'role': User.Role.EMPLOYER,
            'company_name': 'Amazon Web Services',
            'company_website': 'https://aws.amazon.com',
            'company_description': 'Cloud computing services'
        }
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('token', response.data)
        
        # Verify the profile is updated
        new_user = User.objects.get(username='amazon_recruiter')
        self.assertEqual(new_user.role, User.Role.EMPLOYER)
        self.assertEqual(new_user.employer_profile.company_name, 'Amazon Web Services')

    def test_user_login(self):
        url = reverse('login')
        data = {
            'username': 'john_dev',
            'password': 'Password123!'
        }
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['user']['role'], User.Role.CANDIDATE)

    # 2. Job Listing CRUD & Permissions
    def test_job_creation_permissions(self):
        url = reverse('job-list')
        data = {
            'title': 'Junior Python Developer',
            'description': 'Help build web APIs.',
            'requirements': 'Familiarity with Python',
            'location': 'San Francisco',
            'job_type': JobListing.JobType.FULL_TIME,
            'salary_min': 70000,
            'salary_max': 85000
        }
        
        # Unauthenticated user
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

        # Candidate user (Forbidden)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.candidate_user.auth_token.key}')
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Employer user (Allowed)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.employer_user.auth_token.key}')
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(JobListing.objects.filter(title='Junior Python Developer').count(), 1)

    def test_job_update_permissions(self):
        # Employer 1 trying to edit Employer 2's job listing
        url = reverse('job-detail', kwargs={'pk': self.job2.id})
        data = {'title': 'Updated React Developer Title'}
        
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.employer_user.auth_token.key}')
        response = self.client.put(url, data)
        # Forbidden since Google recruiter cannot edit Meta recruiter's job
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Meta recruiter trying to edit Meta recruiter's job listing
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.other_employer.auth_token.key}')
        response = self.client.patch(url, data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['title'], 'Updated React Developer Title')

    # 3. Job Search & Filtering
    def test_job_search_filters(self):
        url = reverse('job-list')

        # Filter by search term 'Django'
        response = self.client.get(url, {'search': 'Django'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], 'Backend Django Engineer')

        # Filter by location
        response = self.client.get(url, {'location': 'New York'})
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], 'Frontend React Developer')

        # Filter by job type
        response = self.client.get(url, {'job_type': JobListing.JobType.REMOTE})
        self.assertEqual(len(response.data), 1)

        # Filter by salary min
        response = self.client.get(url, {'salary_min': 120000})
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], 'Backend Django Engineer')

    # 4. Resume Upload & Validation
    def test_resume_upload(self):
        url = reverse('resume-list')
        
        # Create a mock PDF file
        resume_file = SimpleUploadedFile(
            "resume.pdf", 
            b"fake pdf content", 
            content_type="application/pdf"
        )
        
        # Test candidate can upload
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.candidate_user.auth_token.key}')
        response = self.client.post(url, {'title': 'My Developer CV', 'resume_file': resume_file}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Resume.objects.count(), 1)
        
        # Test employer cannot upload
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.employer_user.auth_token.key}')
        response = self.client.post(url, {'title': 'Resume', 'resume_file': resume_file}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_resume_validation_rejected_format(self):
        url = reverse('resume-list')
        
        # Create a mock exe file (unallowed format)
        bad_file = SimpleUploadedFile(
            "resume.exe", 
            b"fake execution binary content", 
            content_type="application/octet-stream"
        )
        
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.candidate_user.auth_token.key}')
        response = self.client.post(url, {'title': 'Malicious CV', 'resume_file': bad_file}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('resume_file', response.data)

    # 5. Job Application & Status Change
    def test_job_application_flow(self):
        # 1. Upload Resume first
        resume_file = SimpleUploadedFile("cv.pdf", b"pdf content", content_type="application/pdf")
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.candidate_user.auth_token.key}')
        resume_resp = self.client.post(reverse('resume-list'), {'title': 'Test CV', 'resume_file': resume_file}, format='multipart')
        resume_id = resume_resp.data['id']

        # 2. Apply to Google Django Job
        url = reverse('application-list')
        data = {
            'job_listing': self.job1.id,
            'resume': resume_id,
            'cover_letter': 'Hello, here is my application.'
        }
        
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(JobApplication.objects.count(), 1)
        
        # Verify notification triggered for the employer
        notif = Notification.objects.filter(recipient=self.employer_user).latest('created_at')
        self.assertIn('john_dev', notif.message)
        self.assertIn('Backend Django Engineer', notif.message)

        # 3. Test duplicate application is blocked
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Employer updates application status
        app_id = JobApplication.objects.get().id
        status_url = reverse('application-update-status', kwargs={'pk': app_id})
        
        # Candidate tries to change their own application status (forbidden)
        response = self.client.patch(status_url, {'status': JobApplication.ApplicationStatus.ACCEPTED})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Employer updates to ACCEPTED
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.employer_user.auth_token.key}')
        response = self.client.patch(status_url, {'status': JobApplication.ApplicationStatus.ACCEPTED})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], JobApplication.ApplicationStatus.ACCEPTED)

        # Verify candidate notification triggered
        candidate_notif = Notification.objects.filter(recipient=self.candidate_user).latest('created_at')
        self.assertIn('Accepted', candidate_notif.message)

    # 6. Reports & Statistics
    def test_statistics_view(self):
        url = reverse('statistics')
        
        # Employer requests statistics
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.employer_user.auth_token.key}')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['role'], 'employer')
        self.assertIn('total_jobs_posted', response.data)

        # Candidate requests statistics (Forbidden)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.candidate_user.auth_token.key}')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

