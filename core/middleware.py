class Custom404Middleware:
    """
    Middleware that catches 404 responses (including when DEBUG=True in development)
    and renders the custom SolarTrack 404 page (404.html) with solar_hero background.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Intercept 404 responses for web pages, but avoid breaking static files
        if response.status_code == 404:
            if not request.path.startswith("/static/"):
                from core.views import page_not_found
                return page_not_found(request)

        return response
