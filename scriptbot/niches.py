"""Niche presets: search terms for creator discovery and topic seeds for scripts.

Add a new niche by copying the dict below. Keywords drive YouTube channel search and
Instagram hashtag lookups; topics seed script ideas when the analysis is thin.
"""

NICHES = {
    "massage": {
        "label": "Massage therapy and bodywork / everyday musculoskeletal health",
        "youtube_queries": [
            "massage therapist", "massage techniques", "self massage", "neck pain relief",
            "back pain relief stretches", "trigger point release", "sports massage",
            "physical therapy exercises", "chiropractor", "posture correction",
            "lymphatic drainage massage", "foam rolling",
        ],
        "instagram_hashtags": [
            "massagetherapist", "massagetherapy", "selfmassage", "neckpainrelief",
            "backpainrelief", "physicaltherapy", "mobility", "posture",
        ],
        "topics": [
            "tech neck and desk posture", "tension headaches", "lower back tightness after sitting",
            "sleeping positions and neck stiffness", "self massage with a tennis ball",
            "what a massage therapist notices in the first minute", "myths about knots",
            "jaw tension and clenching", "foam rolling mistakes", "when to see a doctor instead",
            "how often to get a massage", "hand and wrist strain from phones",
        ],
        # Scope of practice: what the scripts may and may not imply.
        "scope_notes": (
            "Massage therapists do not diagnose, prescribe, or treat disease. Talk about "
            "relaxation, comfort, mobility, muscle tension and general wellbeing. Refer to a "
            "doctor or physical therapist for numbness, tingling, sharp or radiating pain, "
            "pain after injury, or pain that lasts more than a few weeks."
        ),
    },
}
