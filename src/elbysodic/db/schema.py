"""SQLite schema setup for the tenant-aware forum core."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any, cast

from elbysodic.db.draft_schema import DRAFT_SCHEMA
from elbysodic.db.migrations import (
    AGENT_SCHEMA,
    OAUTH_SCHEMA,
    apply_migrations,
    ensure_tenant_pair_triggers,
)
from elbysodic.db.recovery_schema import RECOVERY_SCHEMA
from elbysodic.db.report_schema import REPORT_SCHEMA
from elbysodic.db.revision_schema import REVISION_SCHEMA
from elbysodic.domain.boards import DEFAULT_SIDEBAR_SECTION_CONFIGS

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS communities (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    host TEXT UNIQUE,
    launch_status TEXT NOT NULL DEFAULT 'backstage',
    default_theme_id INTEGER,
    identity_accent_facet_group_id INTEGER REFERENCES facet_groups(id) ON DELETE SET NULL,
    community_mark_url TEXT,
    community_mark_alt TEXT NOT NULL DEFAULT '',
    world_hero_image_url TEXT,
    world_hero_image_alt TEXT NOT NULL DEFAULT '',
    world_hero_treatment TEXT NOT NULL DEFAULT 'split',
    world_hero_focal_point TEXT NOT NULL DEFAULT 'center',
    world_hero_overlay TEXT NOT NULL DEFAULT 'medium',
    world_hero_height TEXT NOT NULL DEFAULT 'standard',
    enabled_post_profile_variants TEXT NOT NULL DEFAULT '',
    enabled_post_accent_styles TEXT NOT NULL DEFAULT '',
    enabled_post_border_styles TEXT NOT NULL DEFAULT '',
    enabled_post_title_styles TEXT NOT NULL DEFAULT '',
    enabled_post_densities TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_sessions (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    selected_community_id INTEGER REFERENCES communities(id) ON DELETE SET NULL,
    selected_membership_id INTEGER REFERENCES community_memberships(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    expires_at TEXT,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS user_passkey_credentials (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    credential_id BLOB NOT NULL UNIQUE,
    public_key BLOB NOT NULL,
    sign_count INTEGER NOT NULL DEFAULT 0,
    transports TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    last_used_at TEXT
);

CREATE TABLE IF NOT EXISTS command_submissions (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    command_key TEXT NOT NULL,
    token_hash TEXT NOT NULL,
    result_path TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    UNIQUE (community_id, membership_id, command_key, token_hash)
);

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS role_capabilities (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    capability TEXT NOT NULL CHECK (capability IN (
        'manage_applications',
        'manage_casting',
        'manage_navigation',
        'manage_threads',
        'manage_world'
    )),
    created_at TEXT NOT NULL,
    UNIQUE (community_id, role_id, capability)
);

CREATE TABLE IF NOT EXISTS community_memberships (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    username TEXT NOT NULL,
    display_name TEXT NOT NULL,
    avatar_url TEXT,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    default_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    post_count INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    joined_at TEXT NOT NULL,
    UNIQUE (community_id, user_id),
    UNIQUE (community_id, username)
);

CREATE TABLE IF NOT EXISTS community_invitations (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    invited_by_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending',
    expires_at TEXT,
    accepted_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    accepted_membership_id INTEGER REFERENCES community_memberships(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    accepted_at TEXT,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS community_access_requests (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    face_concept TEXT NOT NULL DEFAULT '',
    wanted_hook TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    account_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    invitation_id INTEGER REFERENCES community_invitations(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS community_access_request_events (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    access_request_id INTEGER NOT NULL REFERENCES community_access_requests(id) ON DELETE CASCADE,
    actor_membership_id INTEGER REFERENCES community_memberships(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT NOT NULL,
    invitation_id INTEGER REFERENCES community_invitations(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS community_discovery_profiles (
    community_id INTEGER PRIMARY KEY REFERENCES communities(id) ON DELETE CASCADE,
    premise_archetype TEXT NOT NULL DEFAULT '',
    play_engine TEXT NOT NULL DEFAULT '',
    lore_aperture TEXT NOT NULL DEFAULT '',
    access_model TEXT NOT NULL DEFAULT '',
    application_model TEXT NOT NULL DEFAULT '',
    age_rating TEXT NOT NULL DEFAULT '',
    content_rating TEXT NOT NULL DEFAULT '',
    activity_pace TEXT NOT NULL DEFAULT '',
    activity_expectation TEXT NOT NULL DEFAULT '',
    forum_adjunct TEXT NOT NULL DEFAULT '',
    roster_posture TEXT NOT NULL DEFAULT '',
    catalog_pitch TEXT NOT NULL DEFAULT '',
    onboarding_pitch TEXT NOT NULL DEFAULT '',
    staff_pick_label TEXT NOT NULL DEFAULT '',
    featured_event_material_id INTEGER REFERENCES materials(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS community_discovery_tags (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    tag_type TEXT NOT NULL,
    tag_key TEXT NOT NULL,
    label TEXT NOT NULL,
    search_text TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, tag_type, tag_key)
);

CREATE INDEX IF NOT EXISTS idx_community_discovery_tags_community
ON community_discovery_tags(community_id, tag_type, sort_order, id);

CREATE INDEX IF NOT EXISTS idx_community_discovery_tags_key
ON community_discovery_tags(community_id, tag_key);

CREATE TABLE IF NOT EXISTS community_gateway_slots (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    slot_type TEXT NOT NULL CHECK (
        slot_type IN ('scene_hub', 'wanted_hook', 'guidebook_material')
    ),
    target_id INTEGER NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    label TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slot_type, target_id)
);

CREATE INDEX IF NOT EXISTS idx_community_gateway_slots_order
ON community_gateway_slots(community_id, slot_type, position, id);

CREATE TABLE IF NOT EXISTS characters (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    avatar_url TEXT,
    poster_url TEXT,
    poster_alt TEXT NOT NULL DEFAULT '',
    tagline TEXT NOT NULL DEFAULT '',
    accent_color TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    post_profile_variant TEXT NOT NULL DEFAULT 'bio',
    post_accent_style TEXT NOT NULL DEFAULT 'soft',
    post_border_style TEXT NOT NULL DEFAULT 'hairline',
    post_title_style TEXT NOT NULL DEFAULT 'standard',
    post_density TEXT NOT NULL DEFAULT 'calm',
    application_status TEXT NOT NULL DEFAULT 'accepted',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS staff_audit_events (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    actor_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    actor_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    capability TEXT NOT NULL CHECK (capability IN (
        'manage_applications',
        'manage_casting',
        'manage_navigation',
        'manage_threads',
        'manage_world'
    )),
    target_family TEXT NOT NULL CHECK (length(trim(target_family)) > 0),
    target_id INTEGER,
    action TEXT NOT NULL CHECK (length(trim(action)) > 0),
    outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'rejected', 'failed')),
    reason TEXT NOT NULL DEFAULT '',
    public_aftermath TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS continuity_proposals (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    author_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    author_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    summary TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'draft' CHECK (
        state IN ('draft', 'submitted', 'revision_requested', 'approved', 'rejected', 'archived')
    ),
    visibility TEXT NOT NULL DEFAULT 'private' CHECK (
        visibility IN ('private', 'participants', 'staff', 'public')
    ),
    revision_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (visibility != 'public' OR state = 'approved')
);

CREATE TABLE IF NOT EXISTS continuity_source_citations (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    proposal_id INTEGER NOT NULL REFERENCES continuity_proposals(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('thread', 'post')),
    source_id INTEGER NOT NULL,
    source_thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, proposal_id, source_type, source_id),
    CHECK (source_type != 'thread' OR source_id = source_thread_id)
);

CREATE TABLE IF NOT EXISTS continuity_affected_objects (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    proposal_id INTEGER NOT NULL REFERENCES continuity_proposals(id) ON DELETE CASCADE,
    object_type TEXT NOT NULL CHECK (
        object_type IN ('board', 'character', 'claim', 'material', 'plot_hook', 'reserve', 'thread', 'wanted_ad')
    ),
    object_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, proposal_id, object_type, object_id)
);

CREATE TABLE IF NOT EXISTS continuity_review_events (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    proposal_id INTEGER NOT NULL REFERENCES continuity_proposals(id) ON DELETE CASCADE,
    actor_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    actor_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    action TEXT NOT NULL CHECK (
        action IN ('submitted', 'revision_requested', 'approved', 'rejected', 'archived')
    ),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS canon_entries (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    approved_proposal_id INTEGER NOT NULL REFERENCES continuity_proposals(id) ON DELETE CASCADE,
    approved_by_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    summary TEXT NOT NULL DEFAULT '',
    visibility TEXT NOT NULL DEFAULT 'public' CHECK (visibility = 'public'),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, approved_proposal_id)
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    source_wanted_ad_id INTEGER REFERENCES wanted_ads(id) ON DELETE SET NULL,
    source_wanted_ad_interest_id INTEGER REFERENCES wanted_ad_interests(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft',
    revision_notes TEXT NOT NULL DEFAULT '',
    staff_notes TEXT NOT NULL DEFAULT '',
    checklist TEXT NOT NULL DEFAULT '',
    submitted_at TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, character_id)
);

CREATE TABLE IF NOT EXISTS application_events (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    actor_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    actor_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    from_status TEXT,
    to_status TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS boards (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    parent_board_id INTEGER REFERENCES boards(id) ON DELETE SET NULL,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    board_kind TEXT NOT NULL DEFAULT 'location',
    sidebar_section TEXT NOT NULL DEFAULT '',
    tagline TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    image_url TEXT,
    image_alt TEXT NOT NULL DEFAULT '',
    image_treatment TEXT NOT NULL DEFAULT 'poster',
    image_focal_point TEXT NOT NULL DEFAULT 'center',
    image_overlay TEXT NOT NULL DEFAULT 'medium',
    sort_order INTEGER NOT NULL DEFAULT 0,
    navigation_order INTEGER NOT NULL DEFAULT 0,
    show_in_navigation INTEGER NOT NULL DEFAULT 1,
    is_private INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS sidebar_sections (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    realm TEXT NOT NULL,
    section_key TEXT NOT NULL,
    label TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    show_label INTEGER NOT NULL DEFAULT 0,
    is_system INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, realm, section_key)
);

CREATE TABLE IF NOT EXISTS facet_groups (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    selection_mode TEXT NOT NULL DEFAULT 'multiple',
    visibility TEXT NOT NULL DEFAULT 'public',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS facets (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    facet_group_id INTEGER NOT NULL REFERENCES facet_groups(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    accent_color TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug),
    UNIQUE (community_id, facet_group_id, slug)
);

CREATE TABLE IF NOT EXISTS character_facets (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    facet_id INTEGER NOT NULL REFERENCES facets(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, character_id, facet_id)
);

CREATE TABLE IF NOT EXISTS board_facets (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    board_id INTEGER NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    facet_id INTEGER NOT NULL REFERENCES facets(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, board_id, facet_id)
);

CREATE TABLE IF NOT EXISTS materials (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    material_type TEXT NOT NULL DEFAULT 'guide',
    presentation_variant TEXT NOT NULL DEFAULT 'chapter' CHECK (
        presentation_variant IN ('chapter', 'dossier', 'noticeboard', 'archive')
    ),
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'published',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_featured INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS material_facets (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    facet_id INTEGER NOT NULL REFERENCES facets(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, material_id, facet_id)
);

CREATE TABLE IF NOT EXISTS wanted_ads (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    creator_membership_id INTEGER NOT NULL REFERENCES community_memberships(id),
    creator_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    related_material_id INTEGER REFERENCES materials(id) ON DELETE SET NULL,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    wanted_type TEXT NOT NULL DEFAULT 'plot_role',
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS wanted_ad_facets (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    wanted_ad_id INTEGER NOT NULL REFERENCES wanted_ads(id) ON DELETE CASCADE,
    facet_id INTEGER NOT NULL REFERENCES facets(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, wanted_ad_id, facet_id)
);

CREATE TABLE IF NOT EXISTS wanted_ad_related_characters (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    wanted_ad_id INTEGER NOT NULL REFERENCES wanted_ads(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, wanted_ad_id, character_id)
);

CREATE TABLE IF NOT EXISTS character_plot_hooks (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    author_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    related_material_id INTEGER REFERENCES materials(id) ON DELETE SET NULL,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    hook_type TEXT NOT NULL DEFAULT 'scene',
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, character_id, slug)
);

CREATE TABLE IF NOT EXISTS character_plot_hook_facets (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    plot_hook_id INTEGER NOT NULL REFERENCES character_plot_hooks(id) ON DELETE CASCADE,
    facet_id INTEGER NOT NULL REFERENCES facets(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, plot_hook_id, facet_id)
);

CREATE TABLE IF NOT EXISTS character_plot_hook_interests (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    plot_hook_id INTEGER NOT NULL REFERENCES character_plot_hooks(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'interested',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, plot_hook_id, membership_id, character_id)
);

CREATE TABLE IF NOT EXISTS wanted_ad_interests (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    wanted_ad_id INTEGER NOT NULL REFERENCES wanted_ads(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    character_id INTEGER REFERENCES characters(id) ON DELETE CASCADE,
    prospective_character_name TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'interested',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plotting_rooms (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    owner_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    source_plot_hook_id INTEGER REFERENCES character_plot_hooks(id) ON DELETE SET NULL,
    source_plot_hook_interest_id INTEGER REFERENCES character_plot_hook_interests(id) ON DELETE SET NULL,
    source_wanted_ad_id INTEGER REFERENCES wanted_ads(id) ON DELETE SET NULL,
    source_wanted_ad_interest_id INTEGER REFERENCES wanted_ad_interests(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    next_step TEXT NOT NULL DEFAULT '',
    target_board_id INTEGER REFERENCES boards(id) ON DELETE SET NULL,
    target_thread_id INTEGER REFERENCES threads(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'brainstorming',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, source_plot_hook_interest_id),
    UNIQUE (community_id, source_wanted_ad_interest_id)
);

CREATE TABLE IF NOT EXISTS plotting_room_participants (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    plotting_room_id INTEGER NOT NULL REFERENCES plotting_rooms(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    prospective_character_name TEXT NOT NULL DEFAULT '',
    participant_role TEXT NOT NULL DEFAULT 'participant',
    created_at TEXT NOT NULL,
    UNIQUE (community_id, plotting_room_id, membership_id, character_id)
);

CREATE TABLE IF NOT EXISTS plotting_room_messages (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    plotting_room_id INTEGER NOT NULL REFERENCES plotting_rooms(id) ON DELETE CASCADE,
    author_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    author_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS character_reserves (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    wanted_ad_id INTEGER REFERENCES wanted_ads(id) ON DELETE SET NULL,
    wanted_ad_interest_id INTEGER REFERENCES wanted_ad_interests(id) ON DELETE SET NULL,
    reserve_type TEXT NOT NULL DEFAULT 'wanted',
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, wanted_ad_interest_id)
);

CREATE TABLE IF NOT EXISTS claim_types (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    claim_kind TEXT NOT NULL DEFAULT 'custom',
    description TEXT NOT NULL DEFAULT '',
    visibility TEXT NOT NULL DEFAULT 'public',
    is_required INTEGER NOT NULL DEFAULT 0,
    is_exclusive INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS character_claims (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    claim_type_id INTEGER NOT NULL REFERENCES claim_types(id) ON DELETE CASCADE,
    character_id INTEGER REFERENCES characters(id) ON DELETE CASCADE,
    application_id INTEGER REFERENCES applications(id) ON DELETE SET NULL,
    source_reserve_id INTEGER REFERENCES character_reserves(id) ON DELETE SET NULL,
    value TEXT NOT NULL,
    label TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'claimed',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS application_template_fields (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    field_key TEXT NOT NULL,
    label TEXT NOT NULL,
    field_type TEXT NOT NULL DEFAULT 'text',
    help_text TEXT NOT NULL DEFAULT '',
    placeholder TEXT NOT NULL DEFAULT '',
    options_json TEXT NOT NULL DEFAULT '[]',
    maps_to_claim_type_id INTEGER REFERENCES claim_types(id) ON DELETE SET NULL,
    is_required INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, field_key)
);

CREATE TABLE IF NOT EXISTS application_field_values (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    field_id INTEGER NOT NULL REFERENCES application_template_fields(id) ON DELETE CASCADE,
    value TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, application_id, field_id)
);

CREATE TABLE IF NOT EXISTS realm_interactions (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    interaction_type TEXT NOT NULL DEFAULT 'quiz',
    placement TEXT NOT NULL DEFAULT 'general',
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    result_mode TEXT NOT NULL DEFAULT 'confirmation',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS realm_interaction_questions (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    interaction_id INTEGER NOT NULL REFERENCES realm_interactions(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    help_text TEXT NOT NULL DEFAULT '',
    question_type TEXT NOT NULL DEFAULT 'single_choice',
    is_required INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS realm_interaction_options (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES realm_interaction_questions(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    label TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    result_key TEXT NOT NULL DEFAULT '',
    score INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, question_id, slug)
);

CREATE TABLE IF NOT EXISTS realm_interaction_responses (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    interaction_id INTEGER NOT NULL REFERENCES realm_interactions(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, interaction_id, membership_id)
);

CREATE TABLE IF NOT EXISTS realm_interaction_answers (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    response_id INTEGER NOT NULL REFERENCES realm_interaction_responses(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES realm_interaction_questions(id) ON DELETE CASCADE,
    option_id INTEGER REFERENCES realm_interaction_options(id) ON DELETE CASCADE,
    text_answer TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (community_id, response_id, question_id)
);

CREATE TABLE IF NOT EXISTS threads (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    board_id INTEGER NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    author_membership_id INTEGER NOT NULL REFERENCES community_memberships(id),
    author_character_id INTEGER NOT NULL REFERENCES characters(id),
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    visibility TEXT NOT NULL DEFAULT 'members' CHECK (
        visibility IN ('public_preview', 'members', 'private')
    ),
    location TEXT NOT NULL DEFAULT '',
    timeline TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    posting_mode TEXT NOT NULL DEFAULT 'freeform',
    is_locked INTEGER NOT NULL DEFAULT 0,
    is_pinned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, board_id, slug)
);

CREATE TABLE IF NOT EXISTS thread_facets (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    facet_id INTEGER NOT NULL REFERENCES facets(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, thread_id, facet_id)
);

CREATE TABLE IF NOT EXISTS thread_participants (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    added_at TEXT NOT NULL,
    UNIQUE (community_id, thread_id, character_id)
);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    post_number INTEGER NOT NULL,
    author_membership_id INTEGER NOT NULL REFERENCES community_memberships(id),
    author_character_id INTEGER NOT NULL REFERENCES characters(id),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS post_revisions (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    editor_membership_id INTEGER NOT NULL REFERENCES community_memberships(id),
    previous_body TEXT NOT NULL,
    new_body TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS themes (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    tokens_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (community_id, slug)
);

CREATE TABLE IF NOT EXISTS reactions (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    reaction_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, post_id, membership_id, reaction_key)
);

CREATE TABLE IF NOT EXISTS thread_reads (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    read_at TEXT NOT NULL,
    UNIQUE (community_id, thread_id, membership_id)
);

CREATE TABLE IF NOT EXISTS thread_watches (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, thread_id, membership_id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    thread_id INTEGER REFERENCES threads(id) ON DELETE CASCADE,
    post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,
    wanted_ad_id INTEGER REFERENCES wanted_ads(id) ON DELETE CASCADE,
    wanted_ad_interest_id INTEGER REFERENCES wanted_ad_interests(id) ON DELETE CASCADE,
    character_plot_hook_id INTEGER REFERENCES character_plot_hooks(id) ON DELETE CASCADE,
    plotting_room_id INTEGER REFERENCES plotting_rooms(id) ON DELETE CASCADE,
    character_id INTEGER REFERENCES characters(id) ON DELETE CASCADE,
    actor_membership_id INTEGER NOT NULL REFERENCES community_memberships(id),
    actor_character_id INTEGER REFERENCES characters(id),
    read_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (community_id, membership_id, kind, post_id),
    UNIQUE (community_id, membership_id, kind, wanted_ad_interest_id),
    UNIQUE (community_id, membership_id, kind, character_plot_hook_id),
    UNIQUE (community_id, membership_id, kind, plotting_room_id)
);

CREATE INDEX IF NOT EXISTS idx_boards_community_sort ON boards(community_id, sort_order, name);
CREATE INDEX IF NOT EXISTS idx_threads_community_board ON threads(community_id, board_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_thread_participants_thread ON thread_participants(community_id, thread_id, added_at);
CREATE INDEX IF NOT EXISTS idx_thread_participants_character ON thread_participants(community_id, character_id, thread_id);
CREATE INDEX IF NOT EXISTS idx_posts_community_thread ON posts(community_id, thread_id, created_at);
CREATE INDEX IF NOT EXISTS idx_post_revisions_post ON post_revisions(community_id, post_id, created_at);
CREATE INDEX IF NOT EXISTS idx_memberships_user ON community_memberships(user_id, community_id);
CREATE INDEX IF NOT EXISTS idx_role_capabilities_role
ON role_capabilities(community_id, role_id, capability);
CREATE INDEX IF NOT EXISTS idx_staff_audit_events_community
ON staff_audit_events(community_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_staff_audit_events_actor
ON staff_audit_events(community_id, actor_membership_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_characters_membership ON characters(community_id, membership_id, name);
CREATE INDEX IF NOT EXISTS idx_applications_status ON applications(community_id, status, updated_at);
CREATE INDEX IF NOT EXISTS idx_applications_membership ON applications(community_id, membership_id, status);
CREATE INDEX IF NOT EXISTS idx_application_events_application
ON application_events(community_id, application_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_facet_groups_community_sort ON facet_groups(community_id, sort_order, name);
CREATE INDEX IF NOT EXISTS idx_facets_group_sort ON facets(community_id, facet_group_id, sort_order, name);
CREATE INDEX IF NOT EXISTS idx_character_facets_character ON character_facets(community_id, character_id, facet_id);
CREATE INDEX IF NOT EXISTS idx_character_facets_facet ON character_facets(community_id, facet_id, character_id);
CREATE INDEX IF NOT EXISTS idx_board_facets_board ON board_facets(community_id, board_id, facet_id);
CREATE INDEX IF NOT EXISTS idx_materials_community_sort ON materials(community_id, status, sort_order, title);
CREATE INDEX IF NOT EXISTS idx_material_facets_material ON material_facets(community_id, material_id, facet_id);
CREATE INDEX IF NOT EXISTS idx_material_facets_facet ON material_facets(community_id, facet_id, material_id);
CREATE INDEX IF NOT EXISTS idx_wanted_ads_community_status ON wanted_ads(community_id, status, updated_at);
CREATE INDEX IF NOT EXISTS idx_wanted_ads_creator ON wanted_ads(community_id, creator_character_id, status);
CREATE INDEX IF NOT EXISTS idx_wanted_ad_facets_ad ON wanted_ad_facets(community_id, wanted_ad_id, facet_id);
CREATE INDEX IF NOT EXISTS idx_wanted_ad_related_characters_character ON wanted_ad_related_characters(community_id, character_id, wanted_ad_id);
CREATE INDEX IF NOT EXISTS idx_wanted_ad_interests_ad ON wanted_ad_interests(community_id, wanted_ad_id, status);
CREATE INDEX IF NOT EXISTS idx_wanted_ad_interests_character ON wanted_ad_interests(community_id, character_id, status);
CREATE UNIQUE INDEX IF NOT EXISTS idx_wanted_ad_interests_unique_character
ON wanted_ad_interests(community_id, wanted_ad_id, character_id)
WHERE character_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_wanted_ad_interests_unique_prospective
ON wanted_ad_interests(community_id, wanted_ad_id, membership_id)
WHERE character_id IS NULL;
CREATE INDEX IF NOT EXISTS idx_character_plot_hooks_community_status ON character_plot_hooks(community_id, status, updated_at);
CREATE INDEX IF NOT EXISTS idx_character_plot_hooks_character ON character_plot_hooks(community_id, character_id, status);
CREATE INDEX IF NOT EXISTS idx_character_plot_hook_facets_hook ON character_plot_hook_facets(community_id, plot_hook_id, facet_id);
CREATE INDEX IF NOT EXISTS idx_character_plot_hook_facets_facet ON character_plot_hook_facets(community_id, facet_id, plot_hook_id);
CREATE INDEX IF NOT EXISTS idx_character_plot_hook_interests_hook ON character_plot_hook_interests(community_id, plot_hook_id, status);
CREATE INDEX IF NOT EXISTS idx_character_plot_hook_interests_character ON character_plot_hook_interests(community_id, character_id, status);
CREATE INDEX IF NOT EXISTS idx_plotting_rooms_owner ON plotting_rooms(community_id, owner_membership_id, status, updated_at);
CREATE INDEX IF NOT EXISTS idx_plotting_room_participants_membership ON plotting_room_participants(community_id, membership_id, plotting_room_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_plotting_room_participants_unique_character
ON plotting_room_participants(community_id, plotting_room_id, membership_id, character_id)
WHERE character_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_plotting_room_participants_unique_prospective
ON plotting_room_participants(community_id, plotting_room_id, membership_id, prospective_character_name)
WHERE character_id IS NULL AND prospective_character_name != '';
CREATE UNIQUE INDEX IF NOT EXISTS idx_plotting_room_participants_unique_membership_blank
ON plotting_room_participants(community_id, plotting_room_id, membership_id)
WHERE character_id IS NULL AND prospective_character_name = '';
CREATE INDEX IF NOT EXISTS idx_plotting_room_messages_room
ON plotting_room_messages(community_id, plotting_room_id, id);
CREATE INDEX IF NOT EXISTS idx_character_reserves_character ON character_reserves(community_id, character_id, status);
CREATE INDEX IF NOT EXISTS idx_character_reserves_wanted ON character_reserves(community_id, wanted_ad_id, status);
CREATE INDEX IF NOT EXISTS idx_claim_types_community
ON claim_types(community_id, sort_order, name);
CREATE INDEX IF NOT EXISTS idx_character_claims_community
ON character_claims(community_id, status, claim_type_id, label);
CREATE INDEX IF NOT EXISTS idx_character_claims_character
ON character_claims(community_id, character_id, status);
CREATE INDEX IF NOT EXISTS idx_application_template_fields_community
ON application_template_fields(community_id, sort_order, label);
CREATE INDEX IF NOT EXISTS idx_application_field_values_application
ON application_field_values(community_id, application_id, field_id);
CREATE INDEX IF NOT EXISTS idx_realm_interactions_community
ON realm_interactions(community_id, status, placement, sort_order, title);
CREATE INDEX IF NOT EXISTS idx_realm_interaction_questions_interaction
ON realm_interaction_questions(community_id, interaction_id, sort_order, id);
CREATE INDEX IF NOT EXISTS idx_realm_interaction_options_question
ON realm_interaction_options(community_id, question_id, sort_order, id);
CREATE INDEX IF NOT EXISTS idx_realm_interaction_responses_interaction
ON realm_interaction_responses(community_id, interaction_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_realm_interaction_answers_response
ON realm_interaction_answers(community_id, response_id, question_id);
CREATE INDEX IF NOT EXISTS idx_user_sessions_user
ON user_sessions(user_id, revoked_at, expires_at);
CREATE INDEX IF NOT EXISTS idx_user_passkey_credentials_user
ON user_passkey_credentials(user_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_community_invitations_lookup
ON community_invitations(token_hash, status, expires_at);
CREATE INDEX IF NOT EXISTS idx_community_invitations_community
ON community_invitations(community_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_community_access_requests_community
ON community_access_requests(community_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_community_access_request_events_request
ON community_access_request_events(community_id, access_request_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_thread_facets_thread ON thread_facets(community_id, thread_id, facet_id);
CREATE INDEX IF NOT EXISTS idx_thread_facets_facet ON thread_facets(community_id, facet_id, thread_id);
CREATE INDEX IF NOT EXISTS idx_thread_reads_membership ON thread_reads(community_id, membership_id, thread_id);
CREATE INDEX IF NOT EXISTS idx_thread_watches_membership ON thread_watches(community_id, membership_id, thread_id);
CREATE INDEX IF NOT EXISTS idx_notifications_membership ON notifications(community_id, membership_id, read_at, created_at);
CREATE INDEX IF NOT EXISTS idx_command_submissions_membership
ON command_submissions(community_id, membership_id, created_at);
CREATE INDEX IF NOT EXISTS idx_continuity_proposals_state
ON continuity_proposals(community_id, state, updated_at, id);
CREATE INDEX IF NOT EXISTS idx_continuity_proposals_author
ON continuity_proposals(community_id, author_membership_id, updated_at, id);
CREATE INDEX IF NOT EXISTS idx_continuity_sources_proposal
ON continuity_source_citations(community_id, proposal_id, id);
CREATE INDEX IF NOT EXISTS idx_continuity_affected_proposal
ON continuity_affected_objects(community_id, proposal_id, id);
CREATE INDEX IF NOT EXISTS idx_continuity_reviews_proposal
ON continuity_review_events(community_id, proposal_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_canon_entries_visibility
ON canon_entries(community_id, visibility, updated_at, id);

CREATE TRIGGER IF NOT EXISTS trg_user_sessions_selected_identity_insert
BEFORE INSERT ON user_sessions
WHEN NEW.selected_membership_id IS NOT NULL
BEGIN
    SELECT
        CASE
            WHEN NEW.selected_community_id IS NULL THEN
                RAISE(ABORT, 'selected session identity requires a community')
            WHEN NOT EXISTS (
                SELECT 1
                FROM community_memberships AS membership
                WHERE membership.id = NEW.selected_membership_id
                    AND membership.community_id = NEW.selected_community_id
                    AND membership.user_id = NEW.user_id
                    AND membership.is_active = 1
            ) THEN
                RAISE(ABORT, 'selected session identity must match user and community')
        END;
END;

CREATE TRIGGER IF NOT EXISTS trg_user_sessions_selected_identity_update
BEFORE UPDATE OF user_id, selected_community_id, selected_membership_id
ON user_sessions
WHEN NEW.selected_membership_id IS NOT NULL
BEGIN
    SELECT
        CASE
            WHEN NEW.selected_community_id IS NULL THEN
                RAISE(ABORT, 'selected session identity requires a community')
            WHEN NOT EXISTS (
                SELECT 1
                FROM community_memberships AS membership
                WHERE membership.id = NEW.selected_membership_id
                    AND membership.community_id = NEW.selected_community_id
                    AND membership.user_id = NEW.user_id
                    AND membership.is_active = 1
            ) THEN
                RAISE(ABORT, 'selected session identity must match user and community')
        END;
END;
"""


class SynchronizedCursor:
    """Serialize cursor reads that share one SQLite connection."""

    def __init__(self, cursor: sqlite3.Cursor, lock: RLock) -> None:
        self._cursor = cursor
        self._lock = lock

    def fetchone(self) -> sqlite3.Row | None:
        with self._lock:
            return self._cursor.fetchone()

    def fetchall(self) -> list[sqlite3.Row]:
        with self._lock:
            return self._cursor.fetchall()

    def __iter__(self) -> Any:
        return iter(self.fetchall())

    def __getattr__(self, name: str) -> Any:
        return getattr(self._cursor, name)


class SynchronizedConnection:
    """Thin synchronized wrapper for SQLite access in local threaded servers."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._lock = RLock()

    def execute(self, *args: Any, **kwargs: Any) -> SynchronizedCursor:
        with self._lock:
            return SynchronizedCursor(self._connection.execute(*args, **kwargs), self._lock)

    def executemany(self, *args: Any, **kwargs: Any) -> SynchronizedCursor:
        with self._lock:
            return SynchronizedCursor(self._connection.executemany(*args, **kwargs), self._lock)

    def executescript(self, *args: Any, **kwargs: Any) -> SynchronizedCursor:
        with self._lock:
            return SynchronizedCursor(self._connection.executescript(*args, **kwargs), self._lock)

    def commit(self) -> None:
        with self._lock:
            self._connection.commit()

    def rollback(self) -> None:
        with self._lock:
            self._connection.rollback()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def set_trace_callback(self, trace_callback: Any) -> None:
        with self._lock:
            self._connection.set_trace_callback(trace_callback)

    @property
    def in_transaction(self) -> bool:
        with self._lock:
            return self._connection.in_transaction

    def __getattr__(self, name: str) -> Any:
        return getattr(self._connection, name)


def connect(
    path: str | Path = ":memory:",
    *,
    check_same_thread: bool = True,
) -> sqlite3.Connection:
    connection = sqlite3.connect(path, check_same_thread=check_same_thread)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    if str(path) != ":memory:":
        connection.execute("PRAGMA journal_mode = WAL")
    return cast(sqlite3.Connection, SynchronizedConnection(connection))


def create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        SCHEMA
        + ";".join(
            (
                *AGENT_SCHEMA,
                *OAUTH_SCHEMA,
                *RECOVERY_SCHEMA,
                *REPORT_SCHEMA,
                *DRAFT_SCHEMA,
                *REVISION_SCHEMA,
            )
        )
        + ";"
    )
    _migrate_schema(connection)
    _ensure_sidebar_section_defaults(connection)
    apply_migrations(connection)
    ensure_tenant_pair_triggers(connection)
    connection.commit()


def _migrate_schema(connection: sqlite3.Connection) -> None:
    community_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(communities)").fetchall()
    }
    if "identity_accent_facet_group_id" not in community_columns:
        connection.execute(
            "ALTER TABLE communities ADD COLUMN identity_accent_facet_group_id INTEGER"
        )
    for name in {
        "community_mark_alt",
        "world_hero_image_alt",
        "enabled_post_profile_variants",
        "enabled_post_accent_styles",
        "enabled_post_border_styles",
        "enabled_post_title_styles",
        "enabled_post_densities",
    }:
        if name not in community_columns:
            connection.execute(
                f"ALTER TABLE communities ADD COLUMN {name} TEXT NOT NULL DEFAULT ''"
            )
    for name, default in {
        "world_hero_treatment": "split",
        "world_hero_focal_point": "center",
        "world_hero_overlay": "medium",
        "world_hero_height": "standard",
    }.items():
        if name not in community_columns:
            connection.execute(
                f"ALTER TABLE communities ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'"
            )
    for name in {"community_mark_url", "world_hero_image_url"}:
        if name not in community_columns:
            connection.execute(f"ALTER TABLE communities ADD COLUMN {name} TEXT")

    board_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(boards)").fetchall()
    }
    for name, definition in {
        "parent_board_id": "INTEGER REFERENCES boards(id) ON DELETE SET NULL",
        "board_kind": "TEXT NOT NULL DEFAULT 'location'",
        "sidebar_section": "TEXT NOT NULL DEFAULT ''",
        "tagline": "TEXT NOT NULL DEFAULT ''",
        "image_url": "TEXT",
        "image_alt": "TEXT NOT NULL DEFAULT ''",
        "image_treatment": "TEXT NOT NULL DEFAULT 'poster'",
        "image_focal_point": "TEXT NOT NULL DEFAULT 'center'",
        "image_overlay": "TEXT NOT NULL DEFAULT 'medium'",
        "navigation_order": "INTEGER NOT NULL DEFAULT 0",
        "show_in_navigation": "INTEGER NOT NULL DEFAULT 1",
    }.items():
        if name not in board_columns:
            connection.execute(f"ALTER TABLE boards ADD COLUMN {name} {definition}")
    connection.execute(
        """
        UPDATE boards
        SET navigation_order = sort_order
        WHERE navigation_order = 0 AND sort_order != 0
        """
    )
    connection.execute(
        """
        UPDATE boards
        SET sidebar_section = CASE board_kind
            WHEN 'community' THEN 'community'
            WHEN 'archive' THEN 'community'
            WHEN 'desk' THEN 'desk'
            WHEN 'staff' THEN 'studio'
            ELSE 'locations'
        END
        WHERE sidebar_section = ''
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_boards_parent_sort
        ON boards(community_id, parent_board_id, sort_order, name)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_boards_navigation
        ON boards(community_id, show_in_navigation, sidebar_section, parent_board_id, navigation_order, name)
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS sidebar_sections (
            id INTEGER PRIMARY KEY,
            community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
            realm TEXT NOT NULL,
            section_key TEXT NOT NULL,
            label TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            show_label INTEGER NOT NULL DEFAULT 0,
            is_system INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (community_id, realm, section_key)
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sidebar_sections_realm
        ON sidebar_sections(community_id, realm, sort_order, label)
        """
    )

    character_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(characters)").fetchall()
    }
    if "application_status" not in character_columns:
        connection.execute(
            "ALTER TABLE characters ADD COLUMN application_status TEXT NOT NULL DEFAULT 'accepted'"
        )
    for name, definition in {
        "poster_url": "TEXT",
        "poster_alt": "TEXT NOT NULL DEFAULT ''",
        "tagline": "TEXT NOT NULL DEFAULT ''",
        "accent_color": "TEXT NOT NULL DEFAULT ''",
        "post_profile_variant": "TEXT NOT NULL DEFAULT 'bio'",
        "post_accent_style": "TEXT NOT NULL DEFAULT 'soft'",
        "post_border_style": "TEXT NOT NULL DEFAULT 'hairline'",
        "post_title_style": "TEXT NOT NULL DEFAULT 'standard'",
        "post_density": "TEXT NOT NULL DEFAULT 'calm'",
    }.items():
        if name not in character_columns:
            connection.execute(f"ALTER TABLE characters ADD COLUMN {name} {definition}")
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_characters_application_status
        ON characters(community_id, application_status, updated_at)
        """
    )
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(threads)").fetchall()}
    for name, definition in {
        "status": "TEXT NOT NULL DEFAULT 'active'",
        "location": "TEXT NOT NULL DEFAULT ''",
        "timeline": "TEXT NOT NULL DEFAULT ''",
        "summary": "TEXT NOT NULL DEFAULT ''",
        "posting_mode": "TEXT NOT NULL DEFAULT 'freeform'",
    }.items():
        if name not in columns:
            connection.execute(f"ALTER TABLE threads ADD COLUMN {name} {definition}")
    connection.execute(
        """
        INSERT OR IGNORE INTO thread_participants (
            community_id, thread_id, character_id, added_at
        )
        SELECT community_id, id, author_character_id, created_at
        FROM threads
        """
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO thread_participants (
            community_id, thread_id, character_id, added_at
        )
        SELECT community_id, thread_id, author_character_id, MIN(created_at)
        FROM posts
        GROUP BY community_id, thread_id, author_character_id
        """
    )
    _migrate_posts_schema(connection)
    _migrate_wanted_ad_interests_schema(connection)
    _migrate_notifications_schema(connection)
    _migrate_plotting_rooms_schema(connection)
    _migrate_plotting_room_messages_schema(connection)
    _migrate_applications_schema(connection)


def _migrate_posts_schema(connection: sqlite3.Connection) -> None:
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(posts)").fetchall()}
    if "post_number" not in columns:
        connection.execute("ALTER TABLE posts ADD COLUMN post_number INTEGER")

    rows = connection.execute(
        """
        SELECT id, community_id, thread_id
        FROM posts
        ORDER BY community_id, thread_id, created_at, id
        """
    ).fetchall()
    next_numbers: dict[tuple[int, int], int] = {}
    for row in rows:
        key = (int(row["community_id"]), int(row["thread_id"]))
        post_number = next_numbers.get(key, 1)
        connection.execute(
            """
            UPDATE posts
            SET post_number = ?
            WHERE community_id = ? AND id = ? AND post_number IS NULL
            """,
            (post_number, row["community_id"], row["id"]),
        )
        next_numbers[key] = post_number + 1

    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_posts_thread_post_number
        ON posts(community_id, thread_id, post_number)
        """
    )


def _migrate_applications_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY,
            community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
            membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
            character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
            source_wanted_ad_id INTEGER REFERENCES wanted_ads(id) ON DELETE SET NULL,
            source_wanted_ad_interest_id INTEGER REFERENCES wanted_ad_interests(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            body TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft',
            revision_notes TEXT NOT NULL DEFAULT '',
            staff_notes TEXT NOT NULL DEFAULT '',
            checklist TEXT NOT NULL DEFAULT '',
            submitted_at TEXT,
            reviewed_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (community_id, character_id)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS application_events (
            id INTEGER PRIMARY KEY,
            community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
            application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            actor_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
            actor_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
            from_status TEXT,
            to_status TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_applications_status
        ON applications(community_id, status, updated_at)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_applications_membership
        ON applications(community_id, membership_id, status)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_application_events_application
        ON application_events(community_id, application_id, created_at, id)
        """
    )


def _ensure_sidebar_section_defaults(connection: sqlite3.Connection) -> None:
    for (
        realm,
        section_key,
        label,
        description,
        sort_order,
        show_label,
    ) in DEFAULT_SIDEBAR_SECTION_CONFIGS:
        connection.execute(
            """
            INSERT OR IGNORE INTO sidebar_sections (
                community_id,
                realm,
                section_key,
                label,
                description,
                sort_order,
                show_label,
                is_system,
                created_at,
                updated_at
            )
            SELECT
                id,
                ?,
                ?,
                ?,
                ?,
                ?,
                ?,
                1,
                created_at,
                updated_at
            FROM communities
            """,
            (realm, section_key, label, description, sort_order, int(show_label)),
        )


def _migrate_wanted_ad_interests_schema(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"]: row
        for row in connection.execute("PRAGMA table_info(wanted_ad_interests)").fetchall()
    }
    if "prospective_character_name" in columns and not columns["character_id"]["notnull"]:
        _ensure_wanted_ad_interest_indexes(connection)
        return

    connection.execute("PRAGMA foreign_keys = OFF")
    if "prospective_character_name" not in columns:
        connection.execute(
            """
            ALTER TABLE wanted_ad_interests
            ADD COLUMN prospective_character_name TEXT NOT NULL DEFAULT ''
            """
        )
    connection.execute(
        """
        CREATE TABLE wanted_ad_interests_new (
            id INTEGER PRIMARY KEY,
            community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
            wanted_ad_id INTEGER NOT NULL REFERENCES wanted_ads(id) ON DELETE CASCADE,
            membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
            character_id INTEGER REFERENCES characters(id) ON DELETE CASCADE,
            prospective_character_name TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'interested',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO wanted_ad_interests_new (
            id,
            community_id,
            wanted_ad_id,
            membership_id,
            character_id,
            prospective_character_name,
            note,
            status,
            created_at,
            updated_at
        )
        SELECT
            id,
            community_id,
            wanted_ad_id,
            membership_id,
            character_id,
            prospective_character_name,
            note,
            status,
            created_at,
            updated_at
        FROM wanted_ad_interests
        """
    )
    connection.execute("DROP TABLE wanted_ad_interests")
    connection.execute("ALTER TABLE wanted_ad_interests_new RENAME TO wanted_ad_interests")
    _ensure_wanted_ad_interest_indexes(connection)
    connection.execute("PRAGMA foreign_keys = ON")


def _ensure_wanted_ad_interest_indexes(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_wanted_ad_interests_ad
        ON wanted_ad_interests(community_id, wanted_ad_id, status)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_wanted_ad_interests_character
        ON wanted_ad_interests(community_id, character_id, status)
        """
    )
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_wanted_ad_interests_unique_character
        ON wanted_ad_interests(community_id, wanted_ad_id, character_id)
        WHERE character_id IS NOT NULL
        """
    )
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_wanted_ad_interests_unique_prospective
        ON wanted_ad_interests(community_id, wanted_ad_id, membership_id)
        WHERE character_id IS NULL
        """
    )


def _migrate_plotting_rooms_schema(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(plotting_rooms)").fetchall()
    }
    for name, definition in {
        "notes": "TEXT NOT NULL DEFAULT ''",
        "next_step": "TEXT NOT NULL DEFAULT ''",
        "target_board_id": "INTEGER REFERENCES boards(id) ON DELETE SET NULL",
        "target_thread_id": "INTEGER REFERENCES threads(id) ON DELETE SET NULL",
    }.items():
        if name not in columns:
            connection.execute(f"ALTER TABLE plotting_rooms ADD COLUMN {name} {definition}")
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_plotting_rooms_target_thread
        ON plotting_rooms(community_id, target_thread_id)
        """
    )


def _migrate_plotting_room_messages_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS plotting_room_messages (
            id INTEGER PRIMARY KEY,
            community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
            plotting_room_id INTEGER NOT NULL REFERENCES plotting_rooms(id) ON DELETE CASCADE,
            author_membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
            author_character_id INTEGER REFERENCES characters(id) ON DELETE SET NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_plotting_room_messages_room
        ON plotting_room_messages(community_id, plotting_room_id, id)
        """
    )


def _migrate_notifications_schema(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"]: row
        for row in connection.execute("PRAGMA table_info(notifications)").fetchall()
    }
    if (
        "wanted_ad_id" in columns
        and "wanted_ad_interest_id" in columns
        and "character_plot_hook_id" in columns
        and "plotting_room_id" in columns
        and "character_id" in columns
        and not columns["actor_character_id"]["notnull"]
        and not columns["thread_id"]["notnull"]
        and not columns["post_id"]["notnull"]
    ):
        return

    connection.execute("PRAGMA foreign_keys = OFF")
    for name in (
        "wanted_ad_id",
        "wanted_ad_interest_id",
        "character_plot_hook_id",
        "plotting_room_id",
        "character_id",
    ):
        if name not in columns:
            connection.execute(f"ALTER TABLE notifications ADD COLUMN {name} INTEGER")
    connection.execute(
        """
        CREATE TABLE notifications_new (
            id INTEGER PRIMARY KEY,
            community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
            membership_id INTEGER NOT NULL REFERENCES community_memberships(id) ON DELETE CASCADE,
            kind TEXT NOT NULL,
            thread_id INTEGER REFERENCES threads(id) ON DELETE CASCADE,
            post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,
            wanted_ad_id INTEGER REFERENCES wanted_ads(id) ON DELETE CASCADE,
            wanted_ad_interest_id INTEGER REFERENCES wanted_ad_interests(id) ON DELETE CASCADE,
            character_plot_hook_id INTEGER REFERENCES character_plot_hooks(id) ON DELETE CASCADE,
            plotting_room_id INTEGER REFERENCES plotting_rooms(id) ON DELETE CASCADE,
            character_id INTEGER REFERENCES characters(id) ON DELETE CASCADE,
            actor_membership_id INTEGER NOT NULL REFERENCES community_memberships(id),
            actor_character_id INTEGER REFERENCES characters(id),
            read_at TEXT,
            created_at TEXT NOT NULL,
            UNIQUE (community_id, membership_id, kind, post_id),
            UNIQUE (community_id, membership_id, kind, wanted_ad_interest_id),
            UNIQUE (community_id, membership_id, kind, character_plot_hook_id),
            UNIQUE (community_id, membership_id, kind, plotting_room_id)
        )
        """
    )
    notification_insert = """
    INSERT INTO notifications_new (
        id,
        community_id,
        membership_id,
        kind,
        thread_id,
        post_id,
        wanted_ad_id,
        wanted_ad_interest_id,
        character_plot_hook_id,
        plotting_room_id,
        character_id,
        actor_membership_id,
        actor_character_id,
        read_at,
        created_at
    )
    """
    connection.execute(
        notification_insert
        + """
        SELECT
            id,
            community_id,
            membership_id,
            kind,
            thread_id,
            post_id,
            wanted_ad_id,
            wanted_ad_interest_id,
            character_plot_hook_id,
            plotting_room_id,
            character_id,
            actor_membership_id,
            actor_character_id,
            read_at,
            created_at
        FROM notifications
        """
    )
    connection.execute("DROP TABLE notifications")
    connection.execute("ALTER TABLE notifications_new RENAME TO notifications")
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_notifications_membership
        ON notifications(community_id, membership_id, read_at, created_at)
        """
    )
    connection.execute("PRAGMA foreign_keys = ON")
