from rest_framework import viewsets, permissions, status, mixins
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from django.contrib.auth import authenticate, get_user_model
from django.db.models import Q, Count
from django.shortcuts import get_object_or_404
from .models import User, EmployerProfile, CandidateProfile, JobListing, JobApplication, Resume, Notification
from .serializers import (
    UserSerializer,
    RegisterSerializer,
    EmployerProfileSerializer,
    CandidateProfileSerializer,
    JobListingSerializer,
    ResumeSerializer,
    JobApplicationSerializer,
    JobApplicationStatusUpdateSerializer,
    NotificationSerializer
)

User = get_user_model()

# Custom Permissions
class IsEmployer(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.EMPLOYER

class IsCandidate(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.CANDIDATE

class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.employer == request.user

# Auth API Views
class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            token, created = Token.objects.get_or_create(user=user)
            return Response({
                "user": UserSerializer(user).data,
                "token": token.key,
                "message": "User registered successfully."
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')
        if not username or not password:
            return Response({"error": "Please provide both username and password."}, status=status.HTTP_400_BAD_REQUEST)
        
        user = authenticate(username=username, password=password)
        if not user:
            return Response({"error": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)
            
        token, created = Token.objects.get_or_create(user=user)
        return Response({
            "user": UserSerializer(user).data,
            "token": token.key
        }, status=status.HTTP_200_OK)

class LogoutView(APIView):
    def post(self, request):
        request.user.auth_token.delete()
        return Response({"message": "Successfully logged out."}, status=status.HTTP_200_OK)

class ProfileView(APIView):
    def get(self, request):
        user = request.user
        if user.role == User.Role.EMPLOYER:
            serializer = EmployerProfileSerializer(user.employer_profile)
        elif user.role == User.Role.CANDIDATE:
            serializer = CandidateProfileSerializer(user.candidate_profile)
        else:
            return Response({"detail": "User has no profile role."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serializer.data)

    def put(self, request):
        user = request.user
        if user.role == User.Role.EMPLOYER:
            serializer = EmployerProfileSerializer(user.employer_profile, data=request.data, partial=True)
        elif user.role == User.Role.CANDIDATE:
            serializer = CandidateProfileSerializer(user.candidate_profile, data=request.data, partial=True)
        else:
            return Response({"detail": "User has no profile role."}, status=status.HTTP_400_BAD_REQUEST)

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# Job Listing ViewSet
class JobListingViewSet(viewsets.ModelViewSet):
    queryset = JobListing.objects.all()
    serializer_class = JobListingSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            permission_classes = [permissions.AllowAny]
        elif self.action in ['create']:
            permission_classes = [IsEmployer]
        else:
            permission_classes = [IsEmployer, IsOwnerOrReadOnly]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        queryset = JobListing.objects.filter(is_active=True)
        
        # If employer asks for their own listings specifically
        if self.request.query_params.get('my_listings') == 'true' and self.request.user.is_authenticated:
            if self.request.user.role == User.Role.EMPLOYER:
                return JobListing.objects.filter(employer=self.request.user)
            elif self.request.user.role == User.Role.ADMIN:
                return JobListing.objects.all()
        
        # Advanced Filtering & Job Search Filters
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(description__icontains=search))
            
        location = self.request.query_params.get('location')
        if location:
            queryset = queryset.filter(location__icontains=location)
            
        job_type = self.request.query_params.get('job_type')
        if job_type:
            queryset = queryset.filter(job_type=job_type)
            
        salary_min = self.request.query_params.get('salary_min')
        if salary_min:
            try:
                queryset = queryset.filter(salary_max__gte=float(salary_min))
            except ValueError:
                pass
                
        return queryset.order_by('-created_at')

    def perform_create(self, serializer):
        serializer.save(employer=self.request.user)

# Resume ViewSet
class ResumeViewSet(viewsets.ModelViewSet):
    serializer_class = ResumeSerializer
    permission_classes = [IsCandidate]

    def get_queryset(self):
        return Resume.objects.filter(candidate=self.request.user).order_by('-uploaded_at')

    def perform_create(self, serializer):
        serializer.save(candidate=self.request.user)

# Job Application ViewSet
class JobApplicationViewSet(viewsets.ModelViewSet):
    serializer_class = JobApplicationSerializer

    def get_permissions(self):
        if self.action in ['create']:
            permission_classes = [IsCandidate]
        else:
            permission_classes = [permissions.IsAuthenticated]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.CANDIDATE:
            return JobApplication.objects.filter(candidate=user).order_by('-applied_at')
        elif user.role == User.Role.EMPLOYER:
            return JobApplication.objects.filter(job_listing__employer=user).order_by('-applied_at')
        elif user.role == User.Role.ADMIN or user.is_staff:
            return JobApplication.objects.all().order_by('-applied_at')
        return JobApplication.objects.none()

    def perform_create(self, serializer):
        application = serializer.save(candidate=self.request.user)
        # Trigger employer notification
        job = application.job_listing
        Notification.objects.create(
            recipient=job.employer,
            message=f"Candidate '{self.request.user.username}' has applied for your job listing '{job.title}'."
        )

    @action(detail=True, methods=['patch'], url_path='update-status', permission_classes=[IsEmployer])
    def update_status(self, request, pk=None):
        application = self.get_object()
        
        # Verify the employer owns the job listing
        if application.job_listing.employer != request.user:
            return Response({"detail": "You do not have permission to update applications for this job."},
                            status=status.HTTP_403_FORBIDDEN)
                            
        serializer = JobApplicationStatusUpdateSerializer(application, data=request.data, partial=True)
        if serializer.is_valid():
            new_status = serializer.validated_data.get('status')
            application.status = new_status
            application.save()
            
            # Trigger candidate notification
            Notification.objects.create(
                recipient=application.candidate,
                message=f"Your application status for job listing '{application.job_listing.title}' has been updated to '{application.get_status_display()}'."
            )
            return Response(JobApplicationSerializer(application).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# Notification View
class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user).order_by('-created_at')

    @action(detail=True, methods=['post'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        notification.is_read = True
        notification.save()
        return Response({"status": "Notification marked as read."})

    @action(detail=False, methods=['post'], url_path='mark-all-read')
    def mark_all_read(self, request):
        Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
        return Response({"status": "All notifications marked as read."})

# Reports & Statistics API
class ReportsStatisticsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        
        # If user is Admin or Staff, give global statistics
        if user.is_staff or user.role == User.Role.ADMIN:
            total_jobs = JobListing.objects.count()
            active_jobs = JobListing.objects.filter(is_active=True).count()
            total_candidates = User.objects.filter(role=User.Role.CANDIDATE).count()
            total_employers = User.objects.filter(role=User.Role.EMPLOYER).count()
            total_applications = JobApplication.objects.count()
            
            status_breakdown = JobApplication.objects.values('status').annotate(count=Count('status'))
            status_dict = {item['status']: item['count'] for item in status_breakdown}

            return Response({
                "role": "admin",
                "total_jobs": total_jobs,
                "active_jobs": active_jobs,
                "total_candidates": total_candidates,
                "total_employers": total_employers,
                "total_applications": total_applications,
                "application_status_distribution": status_dict
            })
            
        # If user is Employer, give their recruitment statistics
        elif user.role == User.Role.EMPLOYER:
            my_jobs = JobListing.objects.filter(employer=user)
            total_my_jobs = my_jobs.count()
            active_my_jobs = my_jobs.filter(is_active=True).count()
            
            my_applications = JobApplication.objects.filter(job_listing__employer=user)
            total_received_applications = my_applications.count()
            
            status_breakdown = my_applications.values('status').annotate(count=Count('status'))
            status_dict = {item['status']: item['count'] for item in status_breakdown}

            # Top jobs by applications
            job_rankings = JobListing.objects.filter(employer=user).annotate(
                application_count=Count('applications')
            ).order_by('-application_count')[:5]
            
            rankings_data = [{"job_id": job.id, "title": job.title, "applications": job.application_count} for job in job_rankings]

            return Response({
                "role": "employer",
                "total_jobs_posted": total_my_jobs,
                "active_jobs_posted": active_my_jobs,
                "total_applications_received": total_received_applications,
                "application_status_distribution": status_dict,
                "top_jobs_by_applications": rankings_data
            })
            
        else:
            return Response({"detail": "Only employers and administrators have access to recruitment reports."},
                            status=status.HTTP_403_FORBIDDEN)

