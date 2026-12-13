from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.api import link


class APIRootView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "_links": {
                "self": link("/api/"),
                "authenticate": link("/api/accounts/token/", "POST"),
                "refresh-token": link("/api/accounts/token/refresh/", "POST"),
                "current-user": link("/api/accounts/me/"),
                "users": link("/api/accounts/users/"),
                "employees": link("/api/employees/"),
                "positions": link("/api/recruitment/positions/"),
                "candidates": link("/api/recruitment/candidates/"),
                "applications": link("/api/recruitment/applications/"),
                "recruitment-emails": link("/api/recruitment/emails/"),
                "leave-types": link("/api/leave/types/"),
                "leave-requests": link("/api/leave/requests/"),
                "leave-balances": link("/api/leave/balances/"),
                "leave-approvals": link("/api/leave/approvals/"),
                "offboarding-processes": link("/api/offboarding/processes/"),
                "gmail-status": link("/api/integrations/gmail/status/"),
                "outlook-status": link("/api/integrations/outlook/status/"),
            },
        })
