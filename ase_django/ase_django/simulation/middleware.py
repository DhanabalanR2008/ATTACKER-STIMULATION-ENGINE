"""
Custom CORS Middleware
Allows browser (port 8000 or file://) to call Django API endpoints.
No extra package needed — pure Django middleware.
"""


class CORSMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Handle preflight OPTIONS request from browser
        if request.method == 'OPTIONS':
            response = self._build_cors_response()
            return response

        response = self.get_response(request)
        self._add_cors_headers(response)
        return response

    def _build_cors_response(self):
        from django.http import HttpResponse
        response = HttpResponse()
        self._add_cors_headers(response)
        response.status_code = 200
        return response

    def _add_cors_headers(self, response):
        response['Access-Control-Allow-Origin']  = '*'
        response['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
        response['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRFToken'
        response['Cache-Control']                = 'no-cache'
