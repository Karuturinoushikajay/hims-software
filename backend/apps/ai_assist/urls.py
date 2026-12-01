from django.urls import path

from apps.ai_assist.views import SuggestionReviewView, SuggestionView

urlpatterns = [
    path("ai/suggestions", SuggestionView.as_view(), name="ai-suggestions"),
    path(
        "ai/suggestions/<uuid:suggestion_id>/review",
        SuggestionReviewView.as_view(),
        name="ai-suggestion-review",
    ),
]
