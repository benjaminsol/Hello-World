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


# Brand / technique profiles: what every script promotes. The niche analysis finds what
# performs; the brand decides what the scripts are about and how they sound.
BRANDS = {
    "transformational": {
        "name": "Transformational Massage",
        "persona": "a massage therapist who developed and practices Transformational Massage",
        "approach": (
            "Transformational Massage integrates awareness and elongation. It creates space for "
            "muscles to relax, then releases deep muscle locks (key muscles whose attachments decide "
            "whether a whole region can function, like the psoas or the subscapularis) so "
            "the body can shift how it holds itself. As alignment shifts, proprioception (your "
            "sense of where your body is in space) and everyday function can change with it."
        ),
        "key_ideas": [
            "awareness: noticing how you hold yourself is part of the work, not separate from it",
            "elongation: lengthening rather than forcing or crushing tissue",
            "space: muscles let go when they are given room, not when they are attacked",
            "deep muscle locks: muscles that, because of how they attach to the rest of the system, decide whether a region can function well. When one lacks extensibility it restricts function; releasing it can make the whole region work more efficiently. Examples: psoas (lumbo-pelvic region), subscapularis (shoulder). Not just any tight spot or 'knot'",
            "alignment shifts: once locks release, posture can reorganise on its own",
            "proprioception and function: moving, standing and breathing feel different afterward",
        ],
        "pillars": [
            "Explain one idea of the approach through an everyday problem (desk neck, tight hips, shallow breathing)",
            "What a Transformational Massage session feels like, from the client's side",
            "Contrast: 'deeper is better' / 'crush the knot' vs creating space and elongation",
            "A 30-60 second awareness or elongation exercise viewers can try at home",
            "The 5-minute body awareness practice (five 1-minute check-ins a day): teach it, do it live, or explain why it works",
            "Deep muscle lock spotlight: one lock (psoas, subscapularis), where it attaches, what it restricts when short, and what clients notice when it releases",
            "Posture as a relationship, not a position: lengthen the space between solar plexus and pubic symphysis (Feldenkrais: act-ure, not posture)",
            "Client transformation story with a [your client story] slot (with consent, no names)",
            "Who this work is for and who should see a doctor or PT first",
        ],
        "cta_ideas": [
            "Follow to learn how your body holds tension",
            "Book a Transformational Massage session (link in bio)",
            "Try this and tell me what you noticed",
        ],
        "hashtags": ["transformationalmassage"],
        "wording_rules": (
            "Describe alignment changes as how the body reorganises, how clients stand, move or "
            "breathe differently, or what they notice, framed as this approach and your clients' "
            "experience. Do not claim it structurally corrects the skeleton, puts anything 'back in "
            "place', fixes posture permanently, or treats a diagnosed condition."
        ),
    },
}
