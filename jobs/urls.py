from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    RegisterView,
    LoginView,
    LogoutView,
    ProfileView,
    JobListingViewSet,
    ResumeViewSet,
    JobApplicationViewSet,
    NotificationViewSet,
    ReportsStatisticsView
)

router = DefaultRouter()
router.register(r'jobs', JobListingViewSet, basename='job')
router.register(r'resumes', ResumeViewSet, basename='resume')
router.register(r'applications', JobApplicationViewSet, basename='application')
router.register(r'notifications', NotificationViewSet, basename='notification')

urlpatterns = [
    # Auth routing
    path('auth/register/', RegisterView.as_view(), name='register'),
    path('auth/login/', LoginView.as_view(), name='login'),
    path('auth/logout/', LogoutView.as_view(), name='logout'),
    
    # Profile routing
    path('profile/', ProfileView.as_view(), name='profile'),
    
    # Reports & Stats routing
    path('reports/statistics/', ReportsStatisticsView.as_view(), name='statistics'),
    
    # Router ViewSets
    path('', include(router.urls)),
]
