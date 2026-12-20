/**
 * 由 frontend/scripts/generate-openapi-types.mjs 从 backend/openapi/openapi.json 生成。
 * 不要手改。校验命令：npm run check:types
 */

export type paths = {
    readonly "/api/v1/admin/audit-logs": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Audit Logs */
        readonly get: operations["admin_list_audit_logs"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/audit-logs/{audit_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Audit Log */
        readonly get: operations["admin_get_audit_log"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/dead-letters": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Dead Letters */
        readonly get: operations["admin_dead_letter_list"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/dead-letters/{raw_id}/replay": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Replay Dead Letter */
        readonly post: operations["admin_dead_letter_replay"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/health": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Admin Health */
        readonly get: operations["admin_ops_health"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/logs": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Run Logs */
        readonly get: operations["admin_run_log_list"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/roles": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Roles */
        readonly get: operations["admin_list_roles"];
        readonly put?: never;
        /** Post Role */
        readonly post: operations["admin_create_role"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/roles/{role_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Role */
        readonly get: operations["admin_get_role"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Patch Role Route */
        readonly patch: operations["admin_patch_role"];
        readonly trace?: never;
    };
    readonly "/api/v1/admin/roles/{role_id}/scopes": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        /** Put Role Scopes */
        readonly put: operations["admin_set_role_scopes"];
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/scopes": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Scopes */
        readonly get: operations["admin_list_scopes"];
        readonly put?: never;
        /** Post Scope */
        readonly post: operations["admin_create_scope"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/scopes/{scope_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Patch Scope Route */
        readonly patch: operations["admin_patch_scope"];
        readonly trace?: never;
    };
    readonly "/api/v1/admin/settings": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Settings */
        readonly get: operations["admin_settings_get"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Update Settings */
        readonly patch: operations["admin_settings_update"];
        readonly trace?: never;
    };
    readonly "/api/v1/admin/settings/impact": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Settings Impact */
        readonly get: operations["admin_settings_impact"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/users": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Users */
        readonly get: operations["admin_list_users"];
        readonly put?: never;
        /** Post User */
        readonly post: operations["admin_create_user"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/users/{user_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get User */
        readonly get: operations["admin_get_user"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Patch User Route */
        readonly patch: operations["admin_patch_user"];
        readonly trace?: never;
    };
    readonly "/api/v1/admin/users/{user_id}/disable": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Disable */
        readonly post: operations["admin_disable_user"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/users/{user_id}/password": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Password */
        readonly post: operations["admin_change_password"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/admin/users/{user_id}/roles": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        /** Put User Roles */
        readonly put: operations["admin_set_user_roles"];
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Alert Events */
        readonly get: operations["alert_event_list"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Alert Event */
        readonly get: operations["alert_event_get"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/annotations": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Annotations */
        readonly get: operations["alert_event_annotations"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/assign": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Assign Alert */
        readonly post: operations["alert_event_assign"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/claim": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Claim Alert */
        readonly post: operations["alert_event_claim"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/close": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Close Alert */
        readonly post: operations["alert_event_close"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/handover": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Handover Alert */
        readonly post: operations["alert_event_handover"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/members": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Members */
        readonly get: operations["alert_event_members"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/notes": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Alert Notes */
        readonly get: operations["alert_event_notes_list"];
        readonly put?: never;
        /** Post Alert Note */
        readonly post: operations["alert_event_notes_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/notification-intents": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Alert Notification Intents */
        readonly get: operations["alert_event_notification_intents"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/notification-preview": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Preview Stages */
        readonly post: operations["preview_escalation"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/recover": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Recover */
        readonly post: operations["manual_alert_recover"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/suggestions": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Alert Suggestions */
        readonly get: operations["alert_event_suggestions"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/{event_id}/timeline": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Timeline */
        readonly get: operations["alert_event_timeline"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/manual": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Post Manual */
        readonly post: operations["manual_alert_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/manual/targets": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Manual Targets */
        readonly get: operations["manual_targets"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/alerts/quarantine": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Quarantined Raws */
        readonly get: operations["alert_quarantine_list"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/auth/csrf": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Csrf */
        readonly get: operations["auth_csrf"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/auth/login": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Login Route */
        readonly post: operations["auth_login"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/auth/logout": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Logout Route */
        readonly post: operations["auth_logout"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/auth/me": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Me */
        readonly get: operations["auth_me"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/channels": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Channels */
        readonly get: operations["notification_channels"];
        /** Put Channel */
        readonly put: operations["configure_channel"];
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/channels/{kind}/test": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Test Channel */
        readonly post: operations["channel_test_send"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/contacts": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Contacts */
        readonly get: operations["notification_contacts"];
        /** Put Contact */
        readonly put: operations["configure_contact"];
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/dashboard/summary": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Dashboard Summary */
        readonly get: operations["dashboard_summary"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/inbox": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Inbox */
        readonly get: operations["inbox_list"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/inbox/{message_id}/read": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Mark */
        readonly patch: operations["inbox_mark"];
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Alertmanager */
        readonly get: operations["alertmanager_list"];
        readonly put?: never;
        /** Create Alertmanager Route */
        readonly post: operations["alertmanager_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/{am_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Alertmanager Route */
        readonly get: operations["alertmanager_get"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Patch Alertmanager Route */
        readonly patch: operations["alertmanager_patch"];
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/{am_id}/config-template": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Config Template Route */
        readonly get: operations["alertmanager_config_template"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/{am_id}/prometheus": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        /** Bind Prometheus Route */
        readonly put: operations["alertmanager_bind_prometheus"];
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/{am_id}/rotate-token": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Rotate Token Route */
        readonly post: operations["alertmanager_rotate_token"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/{am_id}/test": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Create Test Route */
        readonly post: operations["alertmanager_create_test_receipt"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/{am_id}/test-receipts": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Test Route */
        readonly get: operations["alertmanager_list_test_receipts"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/{am_id}/webhook": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Webhook Route */
        readonly post: operations["alertmanager_webhook"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/alertmanager/raw/{raw_id}/replay": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Replay Raw Alert */
        readonly post: operations["alertmanager_replay_raw"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/prometheus": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Prometheus */
        readonly get: operations["integration_list_prometheus"];
        readonly put?: never;
        /** Create Prometheus */
        readonly post: operations["integration_create_prometheus"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/prometheus/{prom_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Prometheus */
        readonly get: operations["integration_get_prometheus"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Patch Prometheus */
        readonly patch: operations["integration_patch_prometheus"];
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/prometheus/{prom_id}/alertmanagers": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        /** Bind Alertmanagers */
        readonly put: operations["integration_bind_alertmanagers"];
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/prometheus/{prom_id}/check": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Check Prometheus */
        readonly post: operations["integration_check_prometheus"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/prometheus/{prom_id}/publish": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Publish Prometheus */
        readonly post: operations["integration_publish_prometheus"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/prometheus/{prom_id}/targets": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Prometheus Targets */
        readonly get: operations["integration_list_targets"];
        readonly put?: never;
        /** Create Prometheus Target */
        readonly post: operations["integration_create_target"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/integrations/prometheus/{prom_id}/targets/{target_id}/mappings": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Create Prometheus Mapping */
        readonly post: operations["integration_create_mapping"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/maintenance-windows": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Maintenance Windows */
        readonly get: operations["maintenance_window_list"];
        readonly put?: never;
        /** Create Maintenance Window */
        readonly post: operations["maintenance_window_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/maintenance-windows/{window_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Maintenance Window */
        readonly get: operations["maintenance_window_get"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/maintenance-windows/{window_id}/end": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** End Maintenance Window */
        readonly post: operations["maintenance_window_end"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/maintenance-windows/{window_id}/retry": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Retry Maintenance Window */
        readonly post: operations["maintenance_window_retry"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/maintenance-windows/preview": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Preview Maintenance Window */
        readonly post: operations["maintenance_window_preview"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-jobs": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Jobs */
        readonly get: operations["notification_jobs"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-jobs/{job_id}/reconcile": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Reconcile */
        readonly post: operations["notification_reconcile"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-jobs/{job_id}/retry": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Retry */
        readonly post: operations["notification_retry"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-policies": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Scoped Policies */
        readonly get: operations["notification_policy_list_scoped"];
        readonly put?: never;
        /** Draft */
        readonly post: operations["notification_policy_draft"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-policies/{policy_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Scoped Policy */
        readonly get: operations["notification_policy_get_scoped"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-policies/{policy_id}/disable": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Disable Scoped Policy */
        readonly post: operations["notification_policy_disable"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-policies/{policy_id}/enable": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Enable Scoped Policy */
        readonly post: operations["notification_policy_enable"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-policies/{policy_id}/validate": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Validate Scoped Policy */
        readonly post: operations["notification_policy_validate"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-policies/preflight": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Preflight */
        readonly post: operations["notification_preflight"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-policies/scoped": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Draft Scoped Policy */
        readonly post: operations["notification_policy_draft_scoped"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-windows": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Windows */
        readonly get: operations["window_list"];
        readonly put?: never;
        /** Create Window */
        readonly post: operations["window_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/notification-windows/{window_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Window */
        readonly get: operations["window_get"];
        readonly put?: never;
        readonly post?: never;
        /** Disable Window */
        readonly delete: operations["window_disable"];
        readonly options?: never;
        readonly head?: never;
        /** Patch Window */
        readonly patch: operations["window_patch"];
        readonly trace?: never;
    };
    readonly "/api/v1/releases/{release_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get One */
        readonly get: operations["release_get"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/releases/{release_id}/reconcile": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Reconcile One */
        readonly post: operations["release_reconcile"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/reports/alerts": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Alert Report */
        readonly get: operations["report_alerts"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/reports/alerts/drilldown": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Report Drilldown */
        readonly get: operations["report_alerts_drilldown"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/reports/raw-deliveries": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Raw Deliveries */
        readonly get: operations["report_raw_deliveries"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/resource-groups": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Resource Groups */
        readonly get: operations["resource_group_list"];
        readonly put?: never;
        /** Create Resource Group */
        readonly post: operations["resource_group_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/resource-groups/{group_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Resource Group */
        readonly get: operations["resource_group_get"];
        readonly put?: never;
        readonly post?: never;
        /** Delete Resource Group */
        readonly delete: operations["resource_group_delete"];
        readonly options?: never;
        readonly head?: never;
        /** Patch Resource Group */
        readonly patch: operations["resource_group_patch"];
        readonly trace?: never;
    };
    readonly "/api/v1/resources": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Resources */
        readonly get: operations["resource_list"];
        readonly put?: never;
        /** Create One */
        readonly post: operations["resource_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/resources/{resource_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get One */
        readonly get: operations["resource_get"];
        readonly put?: never;
        readonly post?: never;
        /** Delete One */
        readonly delete: operations["resource_delete"];
        readonly options?: never;
        readonly head?: never;
        /** Patch One */
        readonly patch: operations["resource_patch"];
        readonly trace?: never;
    };
    readonly "/api/v1/resources/{resource_id}/metrics": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Metrics */
        readonly get: operations["resource_metrics"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/resources/{resource_id}/refresh": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Refresh One */
        readonly post: operations["resource_refresh"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/resources/refresh": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Refresh Batch */
        readonly post: operations["resource_refresh_batch"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Rule Page */
        readonly get: operations["rule_list"];
        readonly put?: never;
        /** Create One */
        readonly post: operations["rule_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules/{rule_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get One */
        readonly get: operations["rule_get"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        /** Patch One */
        readonly patch: operations["rule_patch"];
        readonly trace?: never;
    };
    readonly "/api/v1/rules/{rule_id}/diff": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Diff One */
        readonly get: operations["rule_diff"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules/{rule_id}/publish": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Publish One */
        readonly post: operations["rule_publish"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules/{rule_id}/releases": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Release Page */
        readonly get: operations["rule_release_list"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules/{rule_id}/rollback": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Rollback One */
        readonly post: operations["rule_rollback"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules/{rule_id}/versions": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Version Page */
        readonly get: operations["rule_version_list"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules/{rule_id}/versions/{version_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Version One */
        readonly get: operations["rule_version_get"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/rules/preview": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        /** Preview One */
        readonly post: operations["rule_preview"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/topologies": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Topologies */
        readonly get: operations["topology_list"];
        readonly put?: never;
        /** Create Topology */
        readonly post: operations["topology_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/topologies/{graph_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Get Topology */
        readonly get: operations["topology_get"];
        readonly put?: never;
        readonly post?: never;
        /** Delete Topology */
        readonly delete: operations["topology_delete"];
        readonly options?: never;
        readonly head?: never;
        /** Patch Topology */
        readonly patch: operations["topology_update"];
        readonly trace?: never;
    };
    readonly "/api/v1/topologies/{graph_id}/edges": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Topology Edges */
        readonly get: operations["topology_edge_list"];
        readonly put?: never;
        /** Create Topology Edge */
        readonly post: operations["topology_edge_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/topologies/{graph_id}/edges/{edge_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        readonly post?: never;
        /** Delete Topology Edge */
        readonly delete: operations["topology_edge_delete"];
        readonly options?: never;
        readonly head?: never;
        /** Patch Topology Edge */
        readonly patch: operations["topology_edge_update"];
        readonly trace?: never;
    };
    readonly "/api/v1/topologies/{graph_id}/nodes": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** List Topology Nodes */
        readonly get: operations["topology_node_list"];
        readonly put?: never;
        /** Create Topology Node */
        readonly post: operations["topology_node_create"];
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/api/v1/topologies/{graph_id}/nodes/{node_id}": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        readonly put?: never;
        readonly post?: never;
        /** Delete Topology Node */
        readonly delete: operations["topology_node_delete"];
        readonly options?: never;
        readonly head?: never;
        /** Patch Topology Node */
        readonly patch: operations["topology_node_update"];
        readonly trace?: never;
    };
    readonly "/api/v1/topologies/{graph_id}/nodes/{node_id}/resources": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly get?: never;
        /** Bind Topology Node Resources */
        readonly put: operations["topology_node_bind"];
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/health/live": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Live */
        readonly get: operations["health_live"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
    readonly "/health/ready": {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        /** Ready */
        readonly get: operations["health_ready"];
        readonly put?: never;
        readonly post?: never;
        readonly delete?: never;
        readonly options?: never;
        readonly head?: never;
        readonly patch?: never;
        readonly trace?: never;
    };
};
export type webhooks = Record<string, never>;
export type components = {
    schemas: {
        /** AdminHealth */
        readonly AdminHealth: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Dead Letters */
            readonly dead_letters: number;
            readonly drift: components["schemas"]["DriftHealth"];
            readonly integrations: components["schemas"]["IntegrationHealth"];
            readonly notification_failures: components["schemas"]["NotificationFailures"];
            /** Queue Lag Seconds */
            readonly queue_lag_seconds: number | null;
            /** Worker Heartbeat */
            readonly worker_heartbeat: string | null;
        };
        /** AdminSettingsView */
        readonly AdminSettingsView: {
            /** Channel Secrets */
            readonly channel_secrets: readonly components["schemas"]["ChannelSecretRef"][];
            readonly evaluation: components["schemas"]["EvaluationNote"];
            readonly retention: components["schemas"]["RetentionPolicyState"];
            readonly settings: components["schemas"]["PlatformSettings"];
            /** Version */
            readonly version: number;
        };
        /** AlertAnnotationModel */
        readonly AlertAnnotationModel: {
            /** Annotations */
            readonly annotations: {
                readonly [key: string]: string;
            };
            /**
             * Event Id
             * Format: uuid
             */
            readonly event_id: string;
            /** Expr */
            readonly expr: string | null;
            /**
             * Expr Status
             * @enum {string}
             */
            readonly expr_status: "UNAVAILABLE" | "VERIFIED";
            readonly rule_snapshot: components["schemas"]["RuleSnapshotModel"];
        };
        /** AlertAssignRequest */
        readonly AlertAssignRequest: {
            /**
             * Assignee Id
             * Format: uuid
             */
            readonly assignee_id: string;
            /** Reason */
            readonly reason?: string | null;
        };
        /** AlertClaimRequest */
        readonly AlertClaimRequest: Record<string, unknown>;
        /** AlertCloseRequest */
        readonly AlertCloseRequest: {
            /** Description */
            readonly description?: string | null;
            /**
             * Reason
             * @enum {string}
             */
            readonly reason: "RESOLVED_CONFIRMED" | "FALSE_POSITIVE" | "DUPLICATE" | "KNOWN_ISSUE" | "OTHER";
        };
        /** AlertEventDetail */
        readonly AlertEventDetail: {
            /** Aggregation Key */
            readonly aggregation_key: string | null;
            /** Alertname */
            readonly alertname: string | null;
            /** Annotations */
            readonly annotations: {
                readonly [key: string]: string;
            };
            /** Assignee Id */
            readonly assignee_id: string | null;
            /** Claimed At */
            readonly claimed_at: string | null;
            /** Close Description */
            readonly close_description: string | null;
            /** Close Reason */
            readonly close_reason: ("RESOLVED_CONFIRMED" | "FALSE_POSITIVE" | "DUPLICATE" | "KNOWN_ISSUE" | "OTHER") | null;
            /** Closed At */
            readonly closed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Created Severity
             * @enum {string}
             */
            readonly created_severity: "P1" | "P2" | "P3" | "P4";
            /** Description */
            readonly description: string | null;
            /** Expr */
            readonly expr: string | null;
            /**
             * Expr Status
             * @enum {string}
             */
            readonly expr_status: "UNAVAILABLE" | "VERIFIED";
            /** Fingerprint */
            readonly fingerprint: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Identity Key */
            readonly identity_key: string;
            /** Labels */
            readonly labels: {
                readonly [key: string]: string;
            };
            /** Last Firing At */
            readonly last_firing_at: string | null;
            /**
             * Lifecycle Status
             * @enum {string}
             */
            readonly lifecycle_status: "FIRING" | "PROCESSING" | "RECOVERED" | "CLOSED";
            /**
             * Mapping State
             * @enum {string}
             */
            readonly mapping_state: "BOUND" | "PENDING_BIND" | "QUARANTINE";
            /** Node Ids */
            readonly node_ids: readonly string[];
            /** Node Names */
            readonly node_names: readonly string[];
            /** Notification Muted */
            readonly notification_muted: boolean;
            /** Owner Id */
            readonly owner_id: string | null;
            /** Repeat Count */
            readonly repeat_count: number;
            /** Resolved At */
            readonly resolved_at: string | null;
            /** Resource Id */
            readonly resource_id: string | null;
            /** Resource Name */
            readonly resource_name: string | null;
            readonly rule_snapshot: components["schemas"]["RuleSnapshotModel"];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Severity Anomaly */
            readonly severity_anomaly: boolean;
            /** Source Key */
            readonly source_key: string;
            /** Source Residual */
            readonly source_residual: boolean;
            /** Source Still Firing */
            readonly source_still_firing: boolean;
            /**
             * Source Type
             * @enum {string}
             */
            readonly source_type: "AUTO" | "MANUAL";
            /** Suggestion Disclaimer */
            readonly suggestion_disclaimer: string;
            /** Suggestions */
            readonly suggestions: readonly components["schemas"]["AlertSuggestionModel"][];
            /** Title */
            readonly title: string;
            /** Version */
            readonly version: number;
        };
        /** AlertEventModel */
        readonly AlertEventModel: {
            /** Aggregation Key */
            readonly aggregation_key: string | null;
            /** Alertname */
            readonly alertname: string | null;
            /** Assignee Id */
            readonly assignee_id: string | null;
            /** Claimed At */
            readonly claimed_at: string | null;
            /** Close Description */
            readonly close_description: string | null;
            /** Close Reason */
            readonly close_reason: ("RESOLVED_CONFIRMED" | "FALSE_POSITIVE" | "DUPLICATE" | "KNOWN_ISSUE" | "OTHER") | null;
            /** Closed At */
            readonly closed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Created Severity
             * @enum {string}
             */
            readonly created_severity: "P1" | "P2" | "P3" | "P4";
            /** Fingerprint */
            readonly fingerprint: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Identity Key */
            readonly identity_key: string;
            /** Last Firing At */
            readonly last_firing_at: string | null;
            /**
             * Lifecycle Status
             * @enum {string}
             */
            readonly lifecycle_status: "FIRING" | "PROCESSING" | "RECOVERED" | "CLOSED";
            /**
             * Mapping State
             * @enum {string}
             */
            readonly mapping_state: "BOUND" | "PENDING_BIND" | "QUARANTINE";
            /** Notification Muted */
            readonly notification_muted: boolean;
            /** Owner Id */
            readonly owner_id: string | null;
            /** Repeat Count */
            readonly repeat_count: number;
            /** Resolved At */
            readonly resolved_at: string | null;
            /** Resource Id */
            readonly resource_id: string | null;
            /** Resource Name */
            readonly resource_name: string | null;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Severity Anomaly */
            readonly severity_anomaly: boolean;
            /** Source Key */
            readonly source_key: string;
            /** Source Residual */
            readonly source_residual: boolean;
            /** Source Still Firing */
            readonly source_still_firing: boolean;
            /**
             * Source Type
             * @enum {string}
             */
            readonly source_type: "AUTO" | "MANUAL";
            /** Title */
            readonly title: string;
            /** Version */
            readonly version: number;
        };
        /** AlertEventPage */
        readonly AlertEventPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["AlertEventModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** AlertHandoverRequest */
        readonly AlertHandoverRequest: {
            /**
             * Owner Id
             * Format: uuid
             */
            readonly owner_id: string;
            /** Reason */
            readonly reason: string;
        };
        /** AlertmanagerBindingWrite */
        readonly AlertmanagerBindingWrite: {
            /** Am Ids */
            readonly am_ids: readonly string[];
        };
        /** AlertmanagerCreated */
        readonly AlertmanagerCreated: {
            /** Api Endpoint */
            readonly api_endpoint: string;
            /** Config Epoch */
            readonly config_epoch: number;
            /** Credential Ref */
            readonly credential_ref: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Name */
            readonly name: string;
            /** Prom Ids */
            readonly prom_ids: readonly string[];
            /** Ready Epoch */
            readonly ready_epoch: number | null;
            /** Scope Ids */
            readonly scope_ids: readonly string[];
            /** Status */
            readonly status: string;
            /** Token Once */
            readonly token_once: string;
            /** Version */
            readonly version: number;
        };
        /** AlertmanagerModel */
        readonly AlertmanagerModel: {
            /** Api Endpoint */
            readonly api_endpoint: string;
            /** Config Epoch */
            readonly config_epoch: number;
            /** Credential Ref */
            readonly credential_ref: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Name */
            readonly name: string;
            /** Prom Ids */
            readonly prom_ids: readonly string[];
            /** Ready Epoch */
            readonly ready_epoch: number | null;
            /** Scope Ids */
            readonly scope_ids: readonly string[];
            /** Status */
            readonly status: string;
            /** Version */
            readonly version: number;
        };
        /** AlertmanagerPage */
        readonly AlertmanagerPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["AlertmanagerModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** AlertmanagerPatch */
        readonly AlertmanagerPatch: {
            /** Api Endpoint */
            readonly api_endpoint?: string | null;
            /** Credential Ref */
            readonly credential_ref?: string | null;
            /** Name */
            readonly name?: string | null;
            /** Status */
            readonly status?: string | null;
        };
        /** AlertmanagerWrite */
        readonly AlertmanagerWrite: {
            /** Api Endpoint */
            readonly api_endpoint: string;
            /** Credential Ref */
            readonly credential_ref?: string | null;
            /** Name */
            readonly name: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** AlertMemberModel */
        readonly AlertMemberModel: {
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Identity Key */
            readonly identity_key: string;
            /** Labels */
            readonly labels: {
                readonly [key: string]: string;
            };
            /**
             * Last Received At
             * Format: date-time
             */
            readonly last_received_at: string;
            /** Original Severity */
            readonly original_severity: string | null;
            /** Resolved At */
            readonly resolved_at: string | null;
            /** Resource Id */
            readonly resource_id: string | null;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Severity Anomaly */
            readonly severity_anomaly: boolean;
            /** Source Key */
            readonly source_key: string;
            /**
             * Source State
             * @enum {string}
             */
            readonly source_state: "ACTIVE" | "RESOLVED" | "SUPERSEDED";
            /**
             * Starts At
             * Format: date-time
             */
            readonly starts_at: string;
            /** Starts At Exact */
            readonly starts_at_exact: string;
        };
        /** AlertMemberPage */
        readonly AlertMemberPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["AlertMemberModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** AlertNoteCreated */
        readonly AlertNoteCreated: {
            /** Author Display */
            readonly author_display: string;
            /**
             * Author Id
             * Format: uuid
             */
            readonly author_id: string;
            /** Body */
            readonly body: string;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Event Id
             * Format: uuid
             */
            readonly event_id: string;
            /** Event Version */
            readonly event_version: number;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Timeline Seq */
            readonly timeline_seq: number;
        };
        /** AlertNoteCreateRequest */
        readonly AlertNoteCreateRequest: {
            /** Body */
            readonly body: string;
        };
        /** AlertNoteModel */
        readonly AlertNoteModel: {
            /** Author Display */
            readonly author_display: string;
            /**
             * Author Id
             * Format: uuid
             */
            readonly author_id: string;
            /** Body */
            readonly body: string;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Event Id
             * Format: uuid
             */
            readonly event_id: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Timeline Seq */
            readonly timeline_seq: number;
        };
        /** AlertNotePage */
        readonly AlertNotePage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["AlertNoteModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** AlertNotificationIntentModel */
        readonly AlertNotificationIntentModel: {
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /** Dedupe Key */
            readonly dedupe_key: string;
            /**
             * Event Id
             * Format: uuid
             */
            readonly event_id: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * Intent Type
             * @enum {string}
             */
            readonly intent_type: "EVENT_CREATED" | "EVENT_ESCALATED" | "EVENT_CLAIMED" | "EVENT_ASSIGNED" | "EVENT_HANDOVER" | "EVENT_RECOVERED" | "EVENT_CLOSED";
            /**
             * Lifecycle Status
             * @enum {string}
             */
            readonly lifecycle_status: "FIRING" | "PROCESSING" | "RECOVERED" | "CLOSED";
            /** Payload */
            readonly payload: {
                readonly [key: string]: unknown;
            };
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Source Still Firing */
            readonly source_still_firing: boolean;
            /**
             * Status
             * @enum {string}
             */
            readonly status: "PENDING" | "CANCELLED" | "DISPATCHED";
        };
        /** AlertNotificationIntentPage */
        readonly AlertNotificationIntentPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["AlertNotificationIntentModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** AlertReport */
        readonly AlertReport: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Breakdown */
            readonly breakdown?: readonly components["schemas"]["BreakdownRow"][];
            readonly buckets: components["schemas"]["ReportBuckets"];
            /** Business Timezone */
            readonly business_timezone: string;
            /** Close Reasons */
            readonly close_reasons?: readonly components["schemas"]["CloseReasonCount"][];
            /** Closed Throughput */
            readonly closed_throughput: number;
            /** Cohort Closed */
            readonly cohort_closed: number;
            /** Completion Rate */
            readonly completion_rate?: number | null;
            /** Compression Rate */
            readonly compression_rate?: number | null;
            /** Created Count */
            readonly created_count: number;
            /**
             * End
             * Format: date-time
             */
            readonly end: string;
            /**
             * High Created Count
             * @default 0
             */
            readonly high_created_count: number;
            /** High Created Ratio */
            readonly high_created_ratio?: number | null;
            /** New Event Raw Count */
            readonly new_event_raw_count: number;
            /** Raw Firing Count */
            readonly raw_firing_count: number;
            readonly recovery: components["schemas"]["RecoveryStats"];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Settled */
            readonly settled: boolean;
            /**
             * Start
             * Format: date-time
             */
            readonly start: string;
        };
        /** AlertSuggestionModel */
        readonly AlertSuggestionModel: {
            /** Category */
            readonly category: string;
            /** Code */
            readonly code: string;
            /** Steps */
            readonly steps: readonly string[];
            /** Title */
            readonly title: string;
        };
        /** AlertSuggestionResponse */
        readonly AlertSuggestionResponse: {
            /** Disclaimer */
            readonly disclaimer: string;
            /**
             * Event Id
             * Format: uuid
             */
            readonly event_id: string;
            /** Items */
            readonly items: readonly components["schemas"]["AlertSuggestionModel"][];
        };
        /** AlertTimelineModel */
        readonly AlertTimelineModel: {
            /** Action */
            readonly action: string;
            /** Actor Id */
            readonly actor_id: string | null;
            /**
             * Actor Type
             * @enum {string}
             */
            readonly actor_type: "USER" | "SYSTEM";
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Metadata */
            readonly metadata: {
                readonly [key: string]: unknown;
            };
            /**
             * Occurred At
             * Format: date-time
             */
            readonly occurred_at: string;
            /** Seq */
            readonly seq: number;
        };
        /** AlertTimelinePage */
        readonly AlertTimelinePage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["AlertTimelineModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** AppliedVersionModel */
        readonly AppliedVersionModel: {
            /** Desired Version Id */
            readonly desired_version_id: string | null;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
            /** Version Id */
            readonly version_id: string | null;
        };
        /** AuditModel */
        readonly AuditModel: {
            /** Action */
            readonly action: string;
            /** Actor Display */
            readonly actor_display: string | null;
            /** Actor Type */
            readonly actor_type: string;
            /** After */
            readonly after: {
                readonly [key: string]: unknown;
            } | null;
            /** Before */
            readonly before: {
                readonly [key: string]: unknown;
            } | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Object Id */
            readonly object_id: string | null;
            /** Object Type */
            readonly object_type: string;
            /**
             * Occurred At
             * Format: date-time
             */
            readonly occurred_at: string;
            /**
             * Request Id
             * Format: uuid
             */
            readonly request_id: string;
            /** Result */
            readonly result: string;
            /** Scope Id */
            readonly scope_id: string | null;
        };
        /** AuditPage */
        readonly AuditPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["AuditModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** BindRequest */
        readonly BindRequest: {
            /** Resource Ids */
            readonly resource_ids?: readonly string[];
        };
        /** BreakdownKey */
        readonly BreakdownKey: {
            /** Day */
            readonly day?: string | null;
            /** Group Id */
            readonly group_id?: string | null;
            /** Group Name */
            readonly group_name?: string | null;
            /** Resource Id */
            readonly resource_id?: string | null;
            /** Resource Name */
            readonly resource_name?: string | null;
            /** Severity */
            readonly severity?: ("P1" | "P2" | "P3" | "P4") | null;
        };
        /** BreakdownRow */
        readonly BreakdownRow: {
            /** Created */
            readonly created: number;
            readonly key: components["schemas"]["BreakdownKey"];
        };
        /** BusinessScopeModel */
        readonly BusinessScopeModel: {
            /** Code */
            readonly code: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Name */
            readonly name: string;
        };
        /**
         * ChannelInfo
         * @description 渠道输出：引用为掩码（设计 02 credential_ref_masked），不套输入 pattern。
         */
        readonly ChannelInfo: {
            /** Config Epoch */
            readonly config_epoch: number;
            /** Credential Ref */
            readonly credential_ref?: string | null;
            /** Enabled */
            readonly enabled: boolean;
            /** Endpoint Ref */
            readonly endpoint_ref?: string | null;
            /**
             * Kind
             * @enum {string}
             */
            readonly kind: "WECOM" | "SMS" | "EMAIL" | "FEISHU";
            /** Verified Epoch */
            readonly verified_epoch?: number | null;
        };
        /** ChannelInput */
        readonly ChannelInput: {
            /** Credential Ref */
            readonly credential_ref: string;
            /** Enabled */
            readonly enabled: boolean;
            /** Endpoint Ref */
            readonly endpoint_ref: string;
            /**
             * Kind
             * @enum {string}
             */
            readonly kind: "WECOM" | "SMS" | "EMAIL" | "FEISHU";
        };
        /** ChannelSecretRef */
        readonly ChannelSecretRef: {
            /** Credential Ref Masked */
            readonly credential_ref_masked: string | null;
            /** Enabled */
            readonly enabled: boolean;
            /** Kind */
            readonly kind: string;
        };
        /** ChannelTestAccepted */
        readonly ChannelTestAccepted: {
            /**
             * Job Id
             * Format: uuid
             */
            readonly job_id: string;
        };
        /**
         * ChannelTestInput
         * @description 测试发送：显式联系人与渠道 epoch 前置（设计 02：标TEST，独立任务）。
         */
        readonly ChannelTestInput: {
            /** Expected Epoch */
            readonly expected_epoch: number;
            /**
             * Test Contact Id
             * Format: uuid
             */
            readonly test_contact_id: string;
        };
        /** CheckRequest */
        readonly CheckRequest: {
            /** Expected Epoch */
            readonly expected_epoch: number;
            /**
             * Step
             * @enum {string}
             */
            readonly step: "connectivity" | "mapping" | "publish" | "scrape_up";
        };
        /** CheckResult */
        readonly CheckResult: {
            /** Current */
            readonly current: boolean;
            /**
             * Delivery Enabled
             * @constant
             */
            readonly delivery_enabled: false;
            /** Issues */
            readonly issues: readonly string[];
            /** Routes */
            readonly routes: {
                readonly [key: string]: readonly string[];
            };
            /** Version */
            readonly version: number;
        };
        /** CheckResultModel */
        readonly CheckResultModel: {
            /**
             * Checked At
             * Format: date-time
             */
            readonly checked_at: string;
            /** Detail */
            readonly detail: {
                readonly [key: string]: unknown;
            };
            /** Epoch */
            readonly epoch: number;
            /** Error Code */
            readonly error_code: string | null;
            /** Ok */
            readonly ok: boolean;
            /** Step */
            readonly step: string;
        };
        /**
         * CloseReasonCount
         * @description 关闭原因分布（按 closed_at 落入窗口）；UNKNOWN 表示未记录结构化原因。
         */
        readonly CloseReasonCount: {
            /** Count */
            readonly count: number;
            /**
             * Reason
             * @enum {string}
             */
            readonly reason: "RESOLVED_CONFIRMED" | "FALSE_POSITIVE" | "DUPLICATE" | "KNOWN_ISSUE" | "OTHER" | "UNKNOWN";
        };
        /** CompoundCondition */
        readonly CompoundCondition: {
            /**
             * Metric
             * @enum {string}
             */
            readonly metric: "cpu" | "memory";
            /**
             * Operator
             * @enum {string}
             */
            readonly operator: ">" | ">=" | "<" | "<=" | "==";
            /** Threshold */
            readonly threshold: string;
        };
        /** ConfigRevisionModel */
        readonly ConfigRevisionModel: {
            /** Config Epoch */
            readonly config_epoch: number;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
        };
        /** ConfigStateModel */
        readonly ConfigStateModel: {
            /** Applied Revision */
            readonly applied_revision: number;
            /** Blocked */
            readonly blocked: boolean;
            /** Desired Revision */
            readonly desired_revision: number;
            /** Fence */
            readonly fence: number;
            /** State */
            readonly state: string;
        };
        /** ConfigTemplateModel */
        readonly ConfigTemplateModel: {
            /** Required Refs */
            readonly required_refs: readonly string[];
            /** Warnings */
            readonly warnings: readonly string[];
            /** Yaml Template */
            readonly yaml_template: string;
        };
        /** ContactInfo */
        readonly ContactInfo: {
            /** Config Epoch */
            readonly config_epoch: number;
            /** Enabled */
            readonly enabled: boolean;
            /** Endpoint Refs */
            readonly endpoint_refs: {
                readonly [key: string]: string;
            };
            /** Roles */
            readonly roles: readonly ("FIRST_ONCALL" | "SECOND_OWNER" | "MANAGER" | "APP_OWNER")[];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * User Id
             * Format: uuid
             */
            readonly user_id: string;
        };
        /** ContactInput */
        readonly ContactInput: {
            /** Enabled */
            readonly enabled: boolean;
            /** Endpoint Refs */
            readonly endpoint_refs: {
                readonly [key: string]: string;
            };
            /** Roles */
            readonly roles: readonly ("FIRST_ONCALL" | "SECOND_OWNER" | "MANAGER" | "APP_OWNER")[];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * User Id
             * Format: uuid
             */
            readonly user_id: string;
        };
        /** ContactsPage */
        readonly ContactsPage: {
            /** Items */
            readonly items: readonly components["schemas"]["ContactInfo"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** CsrfModel */
        readonly CsrfModel: {
            /** Csrf Token */
            readonly csrf_token: string;
        };
        /** DashboardSummary */
        readonly DashboardSummary: {
            /** Actionable Active */
            readonly actionable_active: number;
            /** Active Total */
            readonly active_total: number;
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Avg Response Seconds */
            readonly avg_response_seconds?: number | null;
            /**
             * Avg Response Window Days
             * @default 7
             */
            readonly avg_response_window_days: number;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Closed Source Active */
            readonly closed_source_active: number;
            /** Health Rate */
            readonly health_rate?: number | null;
            /** Latest Alerts */
            readonly latest_alerts: readonly components["schemas"]["LatestAlertItem"][];
            readonly low_health?: components["schemas"]["LowHealthGuidance"] | null;
            /** Muted Active */
            readonly muted_active: number;
            /** Pending Archive */
            readonly pending_archive: number;
            /** Resource Total */
            readonly resource_total: number;
            /** Risk Objects */
            readonly risk_objects: readonly components["schemas"]["RiskObject"][];
            /** Trend 7D */
            readonly trend_7d: readonly components["schemas"]["TrendDay"][];
        };
        /** DeadLetterItem */
        readonly DeadLetterItem: {
            /** Attempts */
            readonly attempts: number;
            /** Bucket */
            readonly bucket: string;
            /** Error Code */
            readonly error_code: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Processed At */
            readonly processed_at: string | null;
            /**
             * Received At
             * Format: date-time
             */
            readonly received_at: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Severity */
            readonly severity: string;
            /** Source Key */
            readonly source_key: string;
        };
        /** DeadLetterPage */
        readonly DeadLetterPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Cursor */
            readonly cursor: string | null;
            /** Items */
            readonly items: readonly components["schemas"]["DeadLetterItem"][];
        };
        /** DeadLetterReplay */
        readonly DeadLetterReplay: {
            /** Reason */
            readonly reason: string;
        };
        /** DiffChangeModel */
        readonly DiffChangeModel: {
            /** Field */
            readonly field: string;
            /** Left */
            readonly left: string | null;
            /** Right */
            readonly right: string | null;
        };
        /** DisableBody */
        readonly DisableBody: {
            /** Reason */
            readonly reason: string;
        };
        /** DriftHealth */
        readonly DriftHealth: {
            /** Targets Not Applied */
            readonly targets_not_applied: number;
        };
        /** EdgeCreate */
        readonly EdgeCreate: {
            /**
             * From Node Id
             * Format: uuid
             */
            readonly from_node_id: string;
            /**
             * To Node Id
             * Format: uuid
             */
            readonly to_node_id: string;
        };
        /** EdgePage */
        readonly EdgePage: {
            /** Items */
            readonly items: readonly components["schemas"]["TopologyEdgePlain"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** EdgePatch */
        readonly EdgePatch: {
            /**
             * From Node Id
             * Format: uuid
             */
            readonly from_node_id: string;
            /**
             * To Node Id
             * Format: uuid
             */
            readonly to_node_id: string;
        };
        /** ErrorBody */
        readonly ErrorBody: {
            /** Code */
            readonly code: string;
            /** Details */
            readonly details?: {
                readonly [key: string]: unknown;
            };
            /** Message */
            readonly message: string;
            /** Request Id */
            readonly request_id: string;
        };
        /** EvaluationNote */
        readonly EvaluationNote: {
            /** Note */
            readonly note: string;
            /** Stale After Cycles */
            readonly stale_after_cycles: number;
        };
        /** GrantModel */
        readonly GrantModel: {
            /** Permission */
            readonly permission: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** HealthLive */
        readonly HealthLive: {
            /**
             * Status
             * @constant
             */
            readonly status: "ok";
        };
        /** HealthModel */
        readonly HealthModel: {
            /** Active Source Evidence */
            readonly active_source_evidence: readonly {
                readonly [key: string]: unknown;
            }[];
            /**
             * Freshness
             * @enum {string}
             */
            readonly freshness: "FRESH" | "STALE" | "MISSING";
            readonly last_good_metrics: components["schemas"]["LastGoodModel"];
            readonly metrics: components["schemas"]["MetricSnapshotModel"];
            /** Metrics Observed At */
            readonly metrics_observed_at: string | null;
            /**
             * Observed At
             * Format: date-time
             */
            readonly observed_at: string;
            /** Projection Version */
            readonly projection_version: number;
            /** Reason */
            readonly reason: {
                readonly [key: string]: unknown;
            };
            /** Refresh Error Code */
            readonly refresh_error_code: string | null;
            /**
             * Status
             * @enum {string}
             */
            readonly status: "NORMAL" | "WARNING" | "CRITICAL" | "UNKNOWN";
        };
        /** HealthReady */
        readonly HealthReady: {
            readonly checks: components["schemas"]["ReadyChecks"];
            /**
             * Status
             * @enum {string}
             */
            readonly status: "ok" | "unavailable";
        };
        /** HTTPValidationError */
        readonly HTTPValidationError: {
            /** Detail */
            readonly detail?: readonly components["schemas"]["ValidationError"][];
        };
        /** InboxItem */
        readonly InboxItem: {
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Event Id
             * Format: uuid
             */
            readonly event_id: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Read At */
            readonly read_at: string | null;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Subject */
            readonly subject: string;
        };
        /** InboxPage */
        readonly InboxPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Items */
            readonly items: readonly components["schemas"]["InboxItem"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
            /** Unread Count */
            readonly unread_count: number;
        };
        /** IntegrationHealth */
        readonly IntegrationHealth: {
            /** Am Total */
            readonly am_total: number;
            /** Not Ready */
            readonly not_ready: number;
            /** Prom Total */
            readonly prom_total: number;
        };
        /** IntegrationModel */
        readonly IntegrationModel: {
            /** Adapter Type */
            readonly adapter_type: string;
            /** Checks */
            readonly checks: readonly components["schemas"]["CheckResultModel"][];
            /** Config Epoch */
            readonly config_epoch: number;
            readonly config_state: components["schemas"]["ConfigStateModel"];
            /** Credential Ref */
            readonly credential_ref: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Logical Source Id */
            readonly logical_source_id: string;
            /** Name */
            readonly name: string;
            /** Query Endpoint */
            readonly query_endpoint: string;
            /** Ready Epoch */
            readonly ready_epoch: number | null;
            /** Scope Ids */
            readonly scope_ids: readonly string[];
            /** Scrape Interval Seconds */
            readonly scrape_interval_seconds: number;
            /** Status */
            readonly status: string;
            /** Version */
            readonly version: number;
        };
        /** IntegrationPage */
        readonly IntegrationPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["IntegrationModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** IntegrationPatch */
        readonly IntegrationPatch: {
            /** Credential Ref */
            readonly credential_ref?: string | null;
            /** Name */
            readonly name?: string | null;
            /** Query Endpoint */
            readonly query_endpoint?: string | null;
            /** Scrape Interval Seconds */
            readonly scrape_interval_seconds?: number | null;
        };
        /** IntegrationWrite */
        readonly IntegrationWrite: {
            /** Credential Ref */
            readonly credential_ref?: string | null;
            /** Logical Source Id */
            readonly logical_source_id: string;
            /** Name */
            readonly name: string;
            /** Query Endpoint */
            readonly query_endpoint: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Scrape Interval Seconds */
            readonly scrape_interval_seconds: number;
        };
        /** LastGoodModel */
        readonly LastGoodModel: {
            readonly cpu?: components["schemas"]["LastGoodValueModel"] | null;
            readonly memory?: components["schemas"]["LastGoodValueModel"] | null;
        };
        /** LastGoodValueModel */
        readonly LastGoodValueModel: {
            /**
             * Observed At
             * Format: date-time
             */
            readonly observed_at: string;
            /** Unit */
            readonly unit: string;
            /** Value */
            readonly value: string;
        };
        /** LatestAlertItem */
        readonly LatestAlertItem: {
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Created Severity
             * @enum {string}
             */
            readonly created_severity: "P1" | "P2" | "P3" | "P4";
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * Lifecycle Status
             * @enum {string}
             */
            readonly lifecycle_status: "FIRING" | "PROCESSING" | "RECOVERED" | "CLOSED";
            /** Resource Id */
            readonly resource_id: string | null;
            /** Resource Name */
            readonly resource_name: string | null;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Title */
            readonly title: string;
        };
        /** LogEntryItem */
        readonly LogEntryItem: {
            /** Component */
            readonly component: string;
            /** Level */
            readonly level: string;
            /** Message */
            readonly message: string;
            /**
             * Occurred At
             * Format: date-time
             */
            readonly occurred_at: string;
            /** Request Id */
            readonly request_id: string | null;
        };
        /** LogEntryPage */
        readonly LogEntryPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Cursor */
            readonly cursor: string | null;
            /** Items */
            readonly items: readonly components["schemas"]["LogEntryItem"][];
        };
        /** LoginBody */
        readonly LoginBody: {
            /** Csrf Token */
            readonly csrf_token?: string | null;
            /** Password */
            readonly password: string;
            /** Username */
            readonly username: string;
        };
        /**
         * LowHealthGuidance
         * @description FR-DASH-08：阈值来自系统配置；健康率严格低于阈值时触发引导。无资源时整体为 null。
         */
        readonly LowHealthGuidance: {
            /** Threshold */
            readonly threshold: number;
            /** Triggered */
            readonly triggered: boolean;
        };
        /** LowHealthImpact */
        readonly LowHealthImpact: {
            /** Scope Total */
            readonly scope_total: number;
            /** Scopes Below */
            readonly scopes_below: readonly components["schemas"]["ScopeHealth"][];
            /** Threshold */
            readonly threshold: number;
        };
        /** MaintenanceAccepted */
        readonly MaintenanceAccepted: {
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** State */
            readonly state: string;
            /** Version */
            readonly version: number;
        };
        /** MaintenanceEnd */
        readonly MaintenanceEnd: {
            /** Reason */
            readonly reason: string;
        };
        /** MaintenanceMatcher */
        readonly MaintenanceMatcher: {
            /**
             * Isequal
             * @default true
             */
            readonly isEqual: boolean;
            /**
             * Isregex
             * @default false
             */
            readonly isRegex: boolean;
            /** Name */
            readonly name: string;
            /** Value */
            readonly value: string;
        };
        /** MaintenancePreview */
        readonly MaintenancePreview: {
            /** Am Ids */
            readonly am_ids: readonly string[];
            /**
             * Expires At
             * Format: date-time
             */
            readonly expires_at: string;
            /** Matcher */
            readonly matcher: readonly components["schemas"]["MaintenanceMatcher"][];
            /** Preview Hash */
            readonly preview_hash: string;
            /** Resource Count */
            readonly resource_count: number;
            /** Warnings */
            readonly warnings: readonly string[];
        };
        /** MaintenancePreviewRequest */
        readonly MaintenancePreviewRequest: {
            /** Ends At */
            readonly ends_at: string;
            /** Resource Ids */
            readonly resource_ids: readonly string[];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Starts At */
            readonly starts_at: string;
        };
        /** MaintenanceRetry */
        readonly MaintenanceRetry: {
            /** Am Ids */
            readonly am_ids?: readonly string[];
            /** Reason */
            readonly reason: string;
        };
        /** MaintenanceTarget */
        readonly MaintenanceTarget: {
            /**
             * Am Id
             * Format: uuid
             */
            readonly am_id: string;
            /** Applied State */
            readonly applied_state: string;
            /** Desired State */
            readonly desired_state: string;
            /** Error Code */
            readonly error_code: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Silence Id */
            readonly silence_id: string | null;
            /** Version */
            readonly version: number;
        };
        /** MaintenanceWindow */
        readonly MaintenanceWindow: {
            /** As Of */
            readonly as_of?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Ends At
             * Format: date-time
             */
            readonly ends_at: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Matcher */
            readonly matcher: readonly components["schemas"]["MaintenanceMatcher"][];
            /** Preview Hash */
            readonly preview_hash: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Starts At
             * Format: date-time
             */
            readonly starts_at: string;
            /** State */
            readonly state: string;
            /** Targets */
            readonly targets: readonly components["schemas"]["MaintenanceTarget"][];
            /** Version */
            readonly version: number;
        };
        /** MaintenanceWindowCreate */
        readonly MaintenanceWindowCreate: {
            /** Am Ids */
            readonly am_ids: readonly string[];
            /** Ends At */
            readonly ends_at: string;
            /** Matcher */
            readonly matcher: readonly components["schemas"]["MaintenanceMatcher"][];
            /** Preview Hash */
            readonly preview_hash: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Starts At */
            readonly starts_at: string;
        };
        /** MaintenanceWindowPage */
        readonly MaintenanceWindowPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["MaintenanceWindow"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** ManualInput */
        readonly ManualInput: {
            /** Description */
            readonly description?: string | null;
            /** Node Ids */
            readonly node_ids?: readonly string[];
            /** Resource Id */
            readonly resource_id?: string | null;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Title */
            readonly title: string;
        };
        /** ManualTarget */
        readonly ManualTarget: {
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * Kind
             * @enum {string}
             */
            readonly kind: "resource" | "node";
            /** Name */
            readonly name: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** MappingCreated */
        readonly MappingCreated: {
            /** Config Epoch */
            readonly config_epoch: number;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Map Label */
            readonly map_label: string;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
            /** Source Key */
            readonly source_key: string;
            /**
             * Target Id
             * Format: uuid
             */
            readonly target_id: string;
        };
        /** MappingModel */
        readonly MappingModel: {
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Map Label */
            readonly map_label: string;
            /** Source Key */
            readonly source_key: string;
        };
        /** MappingWrite */
        readonly MappingWrite: {
            /**
             * Map Label
             * @default unassigned
             */
            readonly map_label: string;
        };
        /** MarkRead */
        readonly MarkRead: {
            /**
             * Read
             * @constant
             */
            readonly read: true;
        };
        /** MetricPointModel */
        readonly MetricPointModel: {
            /**
             * Timestamp
             * Format: date-time
             */
            readonly timestamp: string;
            /** Value */
            readonly value: string | null;
        };
        /** MetricSeriesItem */
        readonly MetricSeriesItem: {
            /** Labels */
            readonly labels: {
                readonly [key: string]: string;
            };
            /** Points */
            readonly points: readonly components["schemas"]["MetricPointModel"][];
        };
        /** MetricSeriesModel */
        readonly MetricSeriesModel: {
            /** Error Code */
            readonly error_code: string | null;
            /**
             * Freshness
             * @enum {string}
             */
            readonly freshness: "FRESH" | "STALE" | "MISSING";
            readonly last_good: components["schemas"]["LastGoodValueModel"] | null;
            /** Metric */
            readonly metric: string;
            /**
             * Mode
             * @enum {string}
             */
            readonly mode: "instant" | "range";
            /** Observed At */
            readonly observed_at: string | null;
            /**
             * Resource Id
             * Format: uuid
             */
            readonly resource_id: string;
            /** Series */
            readonly series: readonly components["schemas"]["MetricSeriesItem"][];
            /** Unit */
            readonly unit: string;
        };
        /** MetricSnapshotModel */
        readonly MetricSnapshotModel: {
            readonly cpu: components["schemas"]["MetricValueModel"] | null;
            readonly memory: components["schemas"]["MetricValueModel"] | null;
            readonly up: components["schemas"]["MetricValueModel"] | null;
        };
        /** MetricValueModel */
        readonly MetricValueModel: {
            /** Fresh */
            readonly fresh: boolean;
            /**
             * Observed At
             * Format: date-time
             */
            readonly observed_at: string;
            /** Unit */
            readonly unit: string;
            /** Value */
            readonly value: string;
        };
        /** NodeCreate */
        readonly NodeCreate: {
            /** Layout */
            readonly layout?: {
                readonly [key: string]: unknown;
            } | null;
            /** Name */
            readonly name: string;
            /**
             * Type
             * @default service
             */
            readonly type: string;
        };
        /** NodePage */
        readonly NodePage: {
            /** Items */
            readonly items: readonly components["schemas"]["TopologyNodePlain"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** NodePatch */
        readonly NodePatch: {
            /** Layout */
            readonly layout?: {
                readonly [key: string]: unknown;
            } | null;
            /** Name */
            readonly name?: string | null;
            /** Type */
            readonly type?: string | null;
        };
        /** NotificationFailures */
        readonly NotificationFailures: {
            /** Failed */
            readonly failed: number;
            /** Unknown */
            readonly unknown: number;
        };
        /** NotificationJob */
        readonly NotificationJob: {
            /** Attempt Count */
            readonly attempt_count: number;
            /** Channel Kind */
            readonly channel_kind: string;
            /** Event Id */
            readonly event_id?: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Last Error */
            readonly last_error: string | null;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Simulated */
            readonly simulated: boolean;
            /** Status */
            readonly status: string;
            /** Version */
            readonly version: number;
        };
        /** NotificationPage */
        readonly NotificationPage: {
            /** Items */
            readonly items: readonly components["schemas"]["NotificationJob"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** NotificationPolicyCreated */
        readonly NotificationPolicyCreated: {
            /** Enabled */
            readonly enabled: boolean;
            /** Number */
            readonly number: number;
            /**
             * Policy Id
             * Format: uuid
             */
            readonly policy_id: string;
        };
        /** NotificationPolicyDraft */
        readonly NotificationPolicyDraft: {
            /**
             * Recovery Enabled
             * @default true
             */
            readonly recovery_enabled: boolean;
            /** Scope Id */
            readonly scope_id?: string | null;
            readonly stage_routes: components["schemas"]["StageRoutes"];
        };
        /** NotificationPolicyState */
        readonly NotificationPolicyState: {
            /** Active Number */
            readonly active_number?: number | null;
            /** Active Version Id */
            readonly active_version_id?: string | null;
            /** Content Hash */
            readonly content_hash?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /** Enabled */
            readonly enabled: boolean;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Latest Content Hash */
            readonly latest_content_hash?: string | null;
            /** Latest Number */
            readonly latest_number?: number | null;
            /** Latest Recovery Enabled */
            readonly latest_recovery_enabled?: boolean | null;
            readonly latest_stage_routes?: components["schemas"]["StageRoutes"] | null;
            /** Recovery Enabled */
            readonly recovery_enabled?: boolean | null;
            /** Scope Id */
            readonly scope_id: string | null;
            readonly stage_routes?: components["schemas"]["StageRoutes"] | null;
            /** Version */
            readonly version: number;
        };
        /** NotificationPolicyValidate */
        readonly NotificationPolicyValidate: {
            /** Can Enable */
            readonly can_enable: boolean;
            /** Conflicts */
            readonly conflicts: readonly string[];
            /** Current */
            readonly current: boolean;
            /** Issues */
            readonly issues: readonly string[];
            /**
             * Policy Id
             * Format: uuid
             */
            readonly policy_id: string;
        };
        /** PasswordBody */
        readonly PasswordBody: {
            /** Password */
            readonly password: string;
        };
        /** PlatformSettings */
        readonly PlatformSettings: {
            /**
             * Low Health Threshold
             * @default 0.8
             */
            readonly low_health_threshold: number;
            /**
             * Retention Days
             * @default 90
             */
            readonly retention_days: number;
        };
        /** PolicyDraft */
        readonly PolicyDraft: {
            /**
             * Delivery Enabled
             * @constant
             */
            readonly delivery_enabled: false;
            /** Version */
            readonly version: number;
        };
        /** Preflight */
        readonly Preflight: {
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** PreviewSampleModel */
        readonly PreviewSampleModel: {
            /** Labels */
            readonly labels: {
                readonly [key: string]: string;
            };
            /**
             * Observed At
             * Format: date-time
             */
            readonly observed_at: string;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
            /** Value */
            readonly value: string;
        };
        /** PreviewStage */
        readonly PreviewStage: {
            /** Channels */
            readonly channels: readonly string[];
            /**
             * Due At
             * Format: date-time
             */
            readonly due_at: string;
            /** Interval Key */
            readonly interval_key: string;
            /** Muted */
            readonly muted: boolean;
            /**
             * Recorded At
             * Format: date-time
             */
            readonly recorded_at: string;
            /** Roles */
            readonly roles: {
                readonly [key: string]: readonly string[];
            };
            /** Stage */
            readonly stage: string;
        };
        /** PreviewWarningModel */
        readonly PreviewWarningModel: {
            /** Code */
            readonly code: string;
            /** Message */
            readonly message: string;
        };
        /** PrincipalModel */
        readonly PrincipalModel: {
            /** Auth Epoch */
            readonly auth_epoch: number;
            /** Business Scopes */
            readonly business_scopes: readonly components["schemas"]["BusinessScopeModel"][];
            /** Csrf Token */
            readonly csrf_token: string;
            /** Display Name */
            readonly display_name: string;
            /** Global Permissions */
            readonly global_permissions: readonly string[];
            /** Grants */
            readonly grants: readonly components["schemas"]["GrantModel"][];
            /** Landing Route */
            readonly landing_route: string;
            /** Role Codes */
            readonly role_codes: readonly string[];
            /**
             * User Id
             * Format: uuid
             */
            readonly user_id: string;
        };
        /** PromBindingResult */
        readonly PromBindingResult: {
            /** Am Ids */
            readonly am_ids: readonly string[];
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
        };
        /** PrometheusBindingWrite */
        readonly PrometheusBindingWrite: {
            /** Prom Ids */
            readonly prom_ids: readonly string[];
        };
        /** PublishRequest */
        readonly PublishRequest: {
            /** Expected Epoch */
            readonly expected_epoch: number;
            /** Expected Revision */
            readonly expected_revision: number;
        };
        /** QuarantineRawModel */
        readonly QuarantineRawModel: {
            /** Alertname */
            readonly alertname: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Isolation Reason */
            readonly isolation_reason: string | null;
            /** Original Severity */
            readonly original_severity: string | null;
            /**
             * Received At
             * Format: date-time
             */
            readonly received_at: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Source Key */
            readonly source_key: string;
        };
        /** QuarantineRawPage */
        readonly QuarantineRawPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Items */
            readonly items: readonly components["schemas"]["QuarantineRawModel"][];
        };
        /** RawDeliveryItem */
        readonly RawDeliveryItem: {
            /** Bucket */
            readonly bucket: string;
            /** Event Id */
            readonly event_id: string | null;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Identity Key */
            readonly identity_key: string;
            /** Processed At */
            readonly processed_at: string | null;
            /**
             * Received At
             * Format: date-time
             */
            readonly received_at: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Source Key */
            readonly source_key: string;
            /**
             * Source Status
             * @enum {string}
             */
            readonly source_status: "FIRING" | "RESOLVED";
        };
        /** RawDeliveryPage */
        readonly RawDeliveryPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Cursor */
            readonly cursor: string | null;
            /** Items */
            readonly items: readonly components["schemas"]["RawDeliveryItem"][];
        };
        /** RawReplayAccepted */
        readonly RawReplayAccepted: {
            /** Attempts */
            readonly attempts: number;
            /**
             * Batch Id
             * Format: uuid
             */
            readonly batch_id: string;
            /** Bucket */
            readonly bucket: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * Received At
             * Format: date-time
             */
            readonly received_at: string;
        };
        /** RawReplayResult */
        readonly RawReplayResult: {
            /** Attempts */
            readonly attempts: number;
            /**
             * Batch Id
             * Format: uuid
             */
            readonly batch_id: string;
            /** Bucket */
            readonly bucket: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * Received At
             * Format: date-time
             */
            readonly received_at: string;
        };
        /** ReadReceipt */
        readonly ReadReceipt: {
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * Read At
             * Format: date-time
             */
            readonly read_at: string;
        };
        /** ReadyChecks */
        readonly ReadyChecks: {
            /**
             * Database
             * @enum {string}
             */
            readonly database: "ok" | "down";
            /**
             * Schema State
             * @enum {string}
             */
            readonly schema_state: "ok" | "incompatible" | "unknown";
        };
        /** Reconcile */
        readonly Reconcile: {
            /** Evidence Ref */
            readonly evidence_ref: string;
            /** Expected Version */
            readonly expected_version: number;
            /**
             * Outcome
             * @enum {string}
             */
            readonly outcome: "SIMULATED" | "FAILED";
            /** Reason */
            readonly reason: string;
        };
        /** ReconcileRequest */
        readonly ReconcileRequest: {
            /** Prom Ids */
            readonly prom_ids?: readonly string[] | null;
        };
        /**
         * RecoveryStats
         * @description FR-RPT-06：窗口内首次恢复事件的平均恢复时长；零样本为 null。
         */
        readonly RecoveryStats: {
            /** Avg Seconds */
            readonly avg_seconds?: number | null;
            /** Sample Count */
            readonly sample_count: number;
        };
        /** RefreshFailureModel */
        readonly RefreshFailureModel: {
            /** Error Code */
            readonly error_code: string;
            /**
             * Resource Id
             * Format: uuid
             */
            readonly resource_id: string;
        };
        /** RefreshRequest */
        readonly RefreshRequest: {
            /** Resource Ids */
            readonly resource_ids?: readonly string[];
            /** Scope Id */
            readonly scope_id?: string | null;
        };
        /** RefreshResultModel */
        readonly RefreshResultModel: {
            /** Failures */
            readonly failures: readonly components["schemas"]["RefreshFailureModel"][];
            /** Items */
            readonly items: readonly components["schemas"]["ResourceModel"][];
        };
        /** ReleaseFenceModel */
        readonly ReleaseFenceModel: {
            /** Expected Fence */
            readonly expected_fence: number;
            /** Expected Hash */
            readonly expected_hash: string;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
        };
        /** ReleaseModel */
        readonly ReleaseModel: {
            /** Artifact Sha256 */
            readonly artifact_sha256: string;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Previous Release Id */
            readonly previous_release_id: string | null;
            /**
             * Release Type
             * @enum {string}
             */
            readonly release_type: "publish" | "rollback";
            /**
             * Requested By
             * Format: uuid
             */
            readonly requested_by: string;
            /**
             * Rule Id
             * Format: uuid
             */
            readonly rule_id: string;
            /** Rule Version */
            readonly rule_version: number;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Status
             * @enum {string}
             */
            readonly status: "PENDING" | "APPLIED" | "FAILED" | "UNKNOWN" | "PARTIAL";
            /**
             * Target Version Id
             * Format: uuid
             */
            readonly target_version_id: string;
            /** Targets */
            readonly targets: readonly components["schemas"]["ReleaseTargetModel"][];
        };
        /** ReleasePage */
        readonly ReleasePage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["ReleaseModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** ReleaseTargetModel */
        readonly ReleaseTargetModel: {
            /** Artifact Sha256 */
            readonly artifact_sha256: string;
            /** Error Code */
            readonly error_code: string | null;
            /** Error Message */
            readonly error_message: string | null;
            /** Fence Token */
            readonly fence_token: number;
            /** Finished At */
            readonly finished_at: string | null;
            /** Marker */
            readonly marker: string;
            /** Observed Hash */
            readonly observed_hash: string | null;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
            /** Started At */
            readonly started_at: string | null;
            /**
             * Status
             * @enum {string}
             */
            readonly status: "PENDING" | "WRITING" | "RELOADING" | "VERIFYING" | "APPLIED" | "FAILED" | "UNKNOWN";
        };
        /** ReportBuckets */
        readonly ReportBuckets: {
            /** Closed Active */
            readonly closed_active: number;
            /** Dead Letter */
            readonly dead_letter: number;
            /** Merged */
            readonly merged: number;
            /** Pending */
            readonly pending: number;
            /** Resolved */
            readonly resolved: number;
            /** Stale */
            readonly stale: number;
        };
        /** ReportDrillItem */
        readonly ReportDrillItem: {
            /** Close Reason */
            readonly close_reason?: string | null;
            /** Closed At */
            readonly closed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Created Severity
             * @enum {string}
             */
            readonly created_severity: "P1" | "P2" | "P3" | "P4";
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * Lifecycle Status
             * @enum {string}
             */
            readonly lifecycle_status: "FIRING" | "PROCESSING" | "RECOVERED" | "CLOSED";
            /** Resolved At */
            readonly resolved_at?: string | null;
            /** Resource Id */
            readonly resource_id: string | null;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Title */
            readonly title: string;
        };
        /** ReportDrillPage */
        readonly ReportDrillPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["ReportDrillItem"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** ResourceGroup */
        readonly ResourceGroup: {
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Member Count */
            readonly member_count: number;
            /** Name */
            readonly name: string;
            /** Resource Ids */
            readonly resource_ids: readonly string[];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** ResourceGroupCreate */
        readonly ResourceGroupCreate: {
            /** Name */
            readonly name: string;
            /** Resource Ids */
            readonly resource_ids?: readonly string[];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** ResourceGroupPage */
        readonly ResourceGroupPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["ResourceGroup"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** ResourceGroupPatch */
        readonly ResourceGroupPatch: {
            /** Name */
            readonly name?: string | null;
            /** Resource Ids */
            readonly resource_ids?: readonly string[] | null;
        };
        /** ResourceModel */
        readonly ResourceModel: {
            /** Enabled */
            readonly enabled: boolean;
            /** Environment */
            readonly environment: string;
            readonly health: components["schemas"]["HealthModel"];
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Ip */
            readonly ip: string | null;
            /** Name */
            readonly name: string;
            /** Owner Display Name */
            readonly owner_display_name: string | null;
            /** Owner Id */
            readonly owner_id: string | null;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Targets */
            readonly targets: readonly components["schemas"]["ResourceTargetModel"][];
            /** Type */
            readonly type: string;
            /** Version */
            readonly version: number;
        };
        /** ResourcePage */
        readonly ResourcePage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["ResourceModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** ResourcePatch */
        readonly ResourcePatch: {
            /** Enabled */
            readonly enabled?: boolean | null;
            /** Environment */
            readonly environment?: string | null;
            /** Ip */
            readonly ip?: string | null;
            /** Name */
            readonly name?: string | null;
            /** Owner Id */
            readonly owner_id?: string | null;
            /** Target Id */
            readonly target_id?: string | null;
            /** Type */
            readonly type?: string | null;
        };
        /** ResourceTargetModel */
        readonly ResourceTargetModel: {
            /** Critical */
            readonly critical: boolean;
            /** Enabled */
            readonly enabled: boolean;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Instance */
            readonly instance: string;
            /** Job */
            readonly job: string;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
            /** Scrape Interval Seconds */
            readonly scrape_interval_seconds: number;
            /**
             * Target Id
             * Format: uuid
             */
            readonly target_id: string;
        };
        /** ResourceWrite */
        readonly ResourceWrite: {
            /**
             * Enabled
             * @default true
             */
            readonly enabled: boolean;
            /** Environment */
            readonly environment: string;
            /** Ip */
            readonly ip?: string | null;
            /** Name */
            readonly name: string;
            /** Owner Id */
            readonly owner_id?: string | null;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Target Id */
            readonly target_id?: string | null;
            /** Type */
            readonly type: string;
        };
        /** RetentionImpact */
        readonly RetentionImpact: {
            /** Active Events In Range */
            readonly active_events_in_range: number;
            /** Closed Events Older */
            readonly closed_events_older: number;
            /**
             * Cutoff
             * Format: date-time
             */
            readonly cutoff: string;
            /** Effective */
            readonly effective: boolean;
            /** Proposed Days */
            readonly proposed_days: number;
            /** Raw Received Older */
            readonly raw_received_older: number;
        };
        /** RetentionPolicyState */
        readonly RetentionPolicyState: {
            /** Effective */
            readonly effective: boolean;
            /** Note */
            readonly note: string;
            /** Proposed Days */
            readonly proposed_days: number;
            /** Status */
            readonly status: string;
        };
        /** Retry */
        readonly Retry: {
            /** Expected Version */
            readonly expected_version: number;
            /** Reason */
            readonly reason: string;
        };
        /** RiskObject */
        readonly RiskObject: {
            /** Active Alerts */
            readonly active_alerts: number;
            /**
             * Effective Status
             * @enum {string}
             */
            readonly effective_status: "NORMAL" | "WARNING" | "CRITICAL" | "UNKNOWN";
            /** Name */
            readonly name: string;
            /**
             * Resource Id
             * Format: uuid
             */
            readonly resource_id: string;
        };
        /** RoleAssignment */
        readonly RoleAssignment: {
            /** Role Ids */
            readonly role_ids: readonly string[];
        };
        /** RoleCreate */
        readonly RoleCreate: {
            /** Code */
            readonly code: string;
            /** Name */
            readonly name: string;
            /** Permission Codes */
            readonly permission_codes: readonly string[];
            /** Scope Ids */
            readonly scope_ids?: readonly string[];
        };
        /** RoleModel */
        readonly RoleModel: {
            /** Code */
            readonly code: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Name */
            readonly name: string;
            /** Permission Codes */
            readonly permission_codes: readonly string[];
            /** Scope Ids */
            readonly scope_ids: readonly string[];
            /** System */
            readonly system: boolean;
            /** Version */
            readonly version: number;
        };
        /** RolePage */
        readonly RolePage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["RoleModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** RolePatch */
        readonly RolePatch: {
            /** Name */
            readonly name?: string | null;
            /** Permission Codes */
            readonly permission_codes?: readonly string[] | null;
        };
        /** RotateTokenRequest */
        readonly RotateTokenRequest: {
            /** Overlap Seconds */
            readonly overlap_seconds: number;
            /** Reason */
            readonly reason: string;
        };
        /** RotateTokenResult */
        readonly RotateTokenResult: {
            /** Config Epoch */
            readonly config_epoch: number;
            /** Expires Old At */
            readonly expires_old_at: string | null;
            /** Token Once */
            readonly token_once: string;
            /** Version */
            readonly version: number;
        };
        /** RuleDiffModel */
        readonly RuleDiffModel: {
            /** Changes */
            readonly changes: readonly components["schemas"]["DiffChangeModel"][];
            /**
             * Left Version Id
             * Format: uuid
             */
            readonly left_version_id: string;
            /**
             * Right Version Id
             * Format: uuid
             */
            readonly right_version_id: string;
        };
        /** RuleDraft */
        readonly RuleDraft: {
            /** Aggregation Label */
            readonly aggregation_label?: string | null;
            /** Annotations */
            readonly annotations?: {
                readonly [key: string]: string;
            };
            /** Conditions */
            readonly conditions?: readonly components["schemas"]["CompoundCondition"][] | null;
            /**
             * Enabled
             * @default true
             */
            readonly enabled: boolean;
            /** Expr */
            readonly expr?: string | null;
            /** For Seconds */
            readonly for_seconds: number;
            /** Labels */
            readonly labels?: {
                readonly [key: string]: string;
            };
            /** Metric */
            readonly metric?: string | null;
            /**
             * Mode
             * @enum {string}
             */
            readonly mode: "THRESHOLD" | "PROMQL" | "COMPOUND";
            /** Name */
            readonly name: string;
            /** Operator */
            readonly operator?: string | null;
            /** Resource Ids */
            readonly resource_ids?: readonly string[];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Target Prom Ids */
            readonly target_prom_ids: readonly string[];
            /** Threshold */
            readonly threshold?: string | null;
        };
        /** RuleModel */
        readonly RuleModel: {
            /** Aggregation Label */
            readonly aggregation_label: string | null;
            /** Annotations */
            readonly annotations: {
                readonly [key: string]: string;
            };
            /** Applied Version Id */
            readonly applied_version_id: string | null;
            /** Applied Versions */
            readonly applied_versions: readonly components["schemas"]["AppliedVersionModel"][];
            /** Conditions */
            readonly conditions?: readonly components["schemas"]["CompoundCondition"][] | null;
            /** Desired Version Id */
            readonly desired_version_id: string | null;
            /**
             * Draft Version Id
             * Format: uuid
             */
            readonly draft_version_id: string;
            /** Enabled */
            readonly enabled: boolean;
            /** Expr */
            readonly expr: string;
            /** For Seconds */
            readonly for_seconds: number;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Labels */
            readonly labels: {
                readonly [key: string]: string;
            };
            /** Latest Version */
            readonly latest_version: number;
            /** Metric */
            readonly metric: string | null;
            /**
             * Mode
             * @enum {string}
             */
            readonly mode: "THRESHOLD" | "PROMQL" | "COMPOUND";
            /** Name */
            readonly name: string;
            /** Operator */
            readonly operator: string | null;
            /** Preview Hash */
            readonly preview_hash: string;
            /** Rendered Annotations */
            readonly rendered_annotations: {
                readonly [key: string]: string;
            };
            /** Rendered Labels */
            readonly rendered_labels: {
                readonly [key: string]: string;
            };
            /** Resource Ids */
            readonly resource_ids: readonly string[];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Stable Alertname */
            readonly stable_alertname: string;
            /** Target Prom Ids */
            readonly target_prom_ids: readonly string[];
            /** Threshold */
            readonly threshold: string | null;
            /** Version */
            readonly version: number;
        };
        /** RulePage */
        readonly RulePage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["RuleModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** RulePatch */
        readonly RulePatch: {
            /** Aggregation Label */
            readonly aggregation_label?: string | null;
            /** Annotations */
            readonly annotations?: {
                readonly [key: string]: string;
            } | null;
            /** Conditions */
            readonly conditions?: readonly components["schemas"]["CompoundCondition"][] | null;
            /** Enabled */
            readonly enabled?: boolean | null;
            /** Expr */
            readonly expr?: string | null;
            /** For Seconds */
            readonly for_seconds?: number | null;
            /** Labels */
            readonly labels?: {
                readonly [key: string]: string;
            } | null;
            /** Metric */
            readonly metric?: string | null;
            /** Mode */
            readonly mode?: ("THRESHOLD" | "PROMQL" | "COMPOUND") | null;
            /** Name */
            readonly name?: string | null;
            /** Operator */
            readonly operator?: string | null;
            /** Resource Ids */
            readonly resource_ids?: readonly string[] | null;
            /** Severity */
            readonly severity?: ("P1" | "P2" | "P3" | "P4") | null;
            /** Target Prom Ids */
            readonly target_prom_ids?: readonly string[] | null;
            /** Threshold */
            readonly threshold?: string | null;
        };
        /** RulePreviewModel */
        readonly RulePreviewModel: {
            /** Canonical Expr */
            readonly canonical_expr: string;
            /** Config Revisions */
            readonly config_revisions: readonly components["schemas"]["ConfigRevisionModel"][];
            /**
             * Expires At
             * Format: date-time
             */
            readonly expires_at: string;
            /** Matched Resource Count */
            readonly matched_resource_count: number;
            /** Matched Target Count */
            readonly matched_target_count: number;
            /** Normalized Diff */
            readonly normalized_diff: readonly components["schemas"]["DiffChangeModel"][];
            /** Preview Hash */
            readonly preview_hash: string;
            /**
             * Sample State
             * @enum {string}
             */
            readonly sample_state: "OK" | "NO_DATA" | "UNAVAILABLE";
            /** Samples */
            readonly samples: readonly components["schemas"]["PreviewSampleModel"][];
            /** Stable Alertname */
            readonly stable_alertname: string | null;
            /** Warnings */
            readonly warnings: readonly components["schemas"]["PreviewWarningModel"][];
        };
        /** RulePreviewRequest */
        readonly RulePreviewRequest: {
            /** Aggregation Label */
            readonly aggregation_label?: string | null;
            /** Annotations */
            readonly annotations?: {
                readonly [key: string]: string;
            };
            /** Conditions */
            readonly conditions?: readonly components["schemas"]["CompoundCondition"][] | null;
            /**
             * Enabled
             * @default true
             */
            readonly enabled: boolean;
            /** Expr */
            readonly expr?: string | null;
            /** For Seconds */
            readonly for_seconds: number;
            /** Labels */
            readonly labels?: {
                readonly [key: string]: string;
            };
            /** Metric */
            readonly metric?: string | null;
            /**
             * Mode
             * @enum {string}
             */
            readonly mode: "THRESHOLD" | "PROMQL" | "COMPOUND";
            /** Name */
            readonly name: string;
            /** Operator */
            readonly operator?: string | null;
            /** Resource Ids */
            readonly resource_ids?: readonly string[];
            /** Rule Id */
            readonly rule_id?: string | null;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Target Prom Ids */
            readonly target_prom_ids: readonly string[];
            /** Threshold */
            readonly threshold?: string | null;
        };
        /** RulePublishRequest */
        readonly RulePublishRequest: {
            /** Preview Hash */
            readonly preview_hash: string;
            /** Targets */
            readonly targets?: readonly components["schemas"]["ReleaseFenceModel"][] | null;
            /**
             * Version Id
             * Format: uuid
             */
            readonly version_id: string;
        };
        /** RuleRollbackRequest */
        readonly RuleRollbackRequest: {
            /** Targets */
            readonly targets?: readonly components["schemas"]["ReleaseFenceModel"][] | null;
            /**
             * Version Id
             * Format: uuid
             */
            readonly version_id: string;
        };
        /** RuleSnapshotModel */
        readonly RuleSnapshotModel: {
            /** Expr */
            readonly expr: string | null;
            /** For Seconds */
            readonly for_seconds: number | null;
            /** Labels */
            readonly labels: {
                readonly [key: string]: string;
            } | null;
            /**
             * Reason
             * @enum {string}
             */
            readonly reason: "HISTORICAL_EXPR_UNVERIFIED" | "PUBLISHED_VERSION";
            /** Release Id */
            readonly release_id: string | null;
            /** Rule Id */
            readonly rule_id: string | null;
            /** Severity */
            readonly severity: ("P1" | "P2" | "P3" | "P4") | null;
            /**
             * Status
             * @enum {string}
             */
            readonly status: "UNAVAILABLE" | "VERIFIED";
            /** Version Id */
            readonly version_id: string | null;
        };
        /** RuleVersionModel */
        readonly RuleVersionModel: {
            /** Aggregation Label */
            readonly aggregation_label: string | null;
            /** Annotations */
            readonly annotations: {
                readonly [key: string]: string;
            };
            /**
             * Author Id
             * Format: uuid
             */
            readonly author_id: string;
            /** Conditions */
            readonly conditions?: readonly components["schemas"]["CompoundCondition"][] | null;
            /** Content Hash */
            readonly content_hash: string;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /** Enabled */
            readonly enabled: boolean;
            /** Expr */
            readonly expr: string;
            /** For Seconds */
            readonly for_seconds: number;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Labels */
            readonly labels: {
                readonly [key: string]: string;
            };
            /** Metric */
            readonly metric: string | null;
            /**
             * Mode
             * @enum {string}
             */
            readonly mode: "THRESHOLD" | "PROMQL" | "COMPOUND";
            /** Name */
            readonly name: string;
            /** Number */
            readonly number: number;
            /** Operator */
            readonly operator: string | null;
            /** Rendered Annotations */
            readonly rendered_annotations: {
                readonly [key: string]: string;
            };
            /** Rendered Labels */
            readonly rendered_labels: {
                readonly [key: string]: string;
            };
            /** Resource Ids */
            readonly resource_ids: readonly string[];
            /**
             * Rule Id
             * Format: uuid
             */
            readonly rule_id: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Severity
             * @enum {string}
             */
            readonly severity: "P1" | "P2" | "P3" | "P4";
            /** Target Prom Ids */
            readonly target_prom_ids: readonly string[];
            /** Threshold */
            readonly threshold: string | null;
        };
        /** RuleVersionPage */
        readonly RuleVersionPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["RuleVersionModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** ScopeAssignment */
        readonly ScopeAssignment: {
            /** Scope Ids */
            readonly scope_ids: readonly string[];
        };
        /** ScopeCreate */
        readonly ScopeCreate: {
            /** Code */
            readonly code: string;
            /** Name */
            readonly name: string;
        };
        /** ScopeHealth */
        readonly ScopeHealth: {
            /** Health Rate */
            readonly health_rate?: number | null;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Scope Name */
            readonly scope_name: string;
        };
        /** ScopeModel */
        readonly ScopeModel: {
            /** Code */
            readonly code: string;
            /** Enabled */
            readonly enabled: boolean;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Kind */
            readonly kind: string;
            /** Name */
            readonly name: string;
            /** Version */
            readonly version: number;
        };
        /** ScopePage */
        readonly ScopePage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["ScopeModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** ScopePatch */
        readonly ScopePatch: {
            /** Enabled */
            readonly enabled?: boolean | null;
            /** Name */
            readonly name?: string | null;
        };
        /** SettingsImpact */
        readonly SettingsImpact: {
            readonly low_health: components["schemas"]["LowHealthImpact"];
            readonly retention: components["schemas"]["RetentionImpact"];
        };
        /**
         * SettingsPatch
         * @description 部分更新；没有任何密钥字段，未知字段（含明文秘密）一律 422。
         */
        readonly SettingsPatch: {
            /** Low Health Threshold */
            readonly low_health_threshold?: number | null;
            /** Retention Days */
            readonly retention_days?: number | null;
        };
        /** StagePreview */
        readonly StagePreview: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /**
             * Delivery Enabled
             * @constant
             */
            readonly delivery_enabled: false;
            /** Eligible */
            readonly eligible: readonly string[];
            /**
             * Event Id
             * Format: uuid
             */
            readonly event_id: string;
            /** Gaps */
            readonly gaps: boolean;
            /** Muted */
            readonly muted: boolean;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Stages */
            readonly stages: readonly components["schemas"]["PreviewStage"][];
        };
        /** StageRoutes */
        readonly StageRoutes: {
            /** Escalation */
            readonly escalation?: {
                readonly [key: string]: {
                    readonly [key: string]: readonly string[];
                };
            } | null;
            /** Initial */
            readonly initial?: {
                readonly [key: string]: readonly string[];
            } | null;
        };
        /** TargetModel */
        readonly TargetModel: {
            /** Enabled */
            readonly enabled: boolean;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Instance */
            readonly instance: string;
            /** Job */
            readonly job: string;
            readonly mapping: components["schemas"]["MappingModel"] | null;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Version */
            readonly version: number;
        };
        /** TargetPage */
        readonly TargetPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["TargetModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** TargetWrite */
        readonly TargetWrite: {
            /** Instance */
            readonly instance: string;
            /** Job */
            readonly job: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** TestReceiptAccepted */
        readonly TestReceiptAccepted: {
            /** Marker Once */
            readonly marker_once: string;
            /**
             * Receipt Id
             * Format: uuid
             */
            readonly receipt_id: string;
            /** Status */
            readonly status: string;
        };
        /** TestReceiptModel */
        readonly TestReceiptModel: {
            /** Config Epoch */
            readonly config_epoch: number;
            /**
             * Created At
             * Format: date-time
             */
            readonly created_at: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Prom Id */
            readonly prom_id: string | null;
            /** Received At */
            readonly received_at: string | null;
            /** Status */
            readonly status: string;
        };
        /** TestReceiptPage */
        readonly TestReceiptPage: {
            /** Items */
            readonly items: readonly components["schemas"]["TestReceiptModel"][];
        };
        /** TestReceiptWrite */
        readonly TestReceiptWrite: {
            /** Expected Epoch */
            readonly expected_epoch: number;
            /**
             * Prom Id
             * Format: uuid
             */
            readonly prom_id: string;
        };
        /** Topology */
        readonly Topology: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Edges */
            readonly edges: readonly components["schemas"]["TopologyEdge"][];
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Name */
            readonly name: string;
            /** Nodes */
            readonly nodes: readonly components["schemas"]["TopologyNode"][];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Version */
            readonly version: number;
        };
        /** TopologyCreate */
        readonly TopologyCreate: {
            /** Name */
            readonly name: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
        };
        /** TopologyEdge */
        readonly TopologyEdge: {
            /** Affected */
            readonly affected: boolean;
            /**
             * From Node Id
             * Format: uuid
             */
            readonly from_node_id: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * To Node Id
             * Format: uuid
             */
            readonly to_node_id: string;
            /** Version */
            readonly version: number;
        };
        /** TopologyEdgePlain */
        readonly TopologyEdgePlain: {
            /**
             * From Node Id
             * Format: uuid
             */
            readonly from_node_id: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /**
             * To Node Id
             * Format: uuid
             */
            readonly to_node_id: string;
            /** Version */
            readonly version: number;
        };
        /** TopologyNode */
        readonly TopologyNode: {
            /**
             * Health
             * @enum {string}
             */
            readonly health: "NORMAL" | "WARNING" | "CRITICAL" | "UNKNOWN";
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Layout */
            readonly layout: {
                readonly [key: string]: unknown;
            } | null;
            /** Name */
            readonly name: string;
            /** Resource Ids */
            readonly resource_ids: readonly string[];
            /** Resource Names */
            readonly resource_names: readonly string[];
            /** Type */
            readonly type: string;
            /** Version */
            readonly version: number;
        };
        /** TopologyNodePlain */
        readonly TopologyNodePlain: {
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Layout */
            readonly layout: {
                readonly [key: string]: unknown;
            } | null;
            /** Name */
            readonly name: string;
            /** Type */
            readonly type: string;
            /** Version */
            readonly version: number;
        };
        /** TopologyPage */
        readonly TopologyPage: {
            /** Items */
            readonly items: readonly components["schemas"]["TopologySummary"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** TopologyRename */
        readonly TopologyRename: {
            /** Name */
            readonly name: string;
        };
        /** TopologySummary */
        readonly TopologySummary: {
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Name */
            readonly name: string;
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /** Version */
            readonly version: number;
        };
        /** TrendDay */
        readonly TrendDay: {
            /** Created */
            readonly created: number;
            /**
             * Date
             * Format: date
             */
            readonly date: string;
        };
        /** UserCreate */
        readonly UserCreate: {
            /** Display Name */
            readonly display_name: string;
            /** Password */
            readonly password: string;
            /** Role Ids */
            readonly role_ids?: readonly string[];
            /** Username */
            readonly username: string;
        };
        /** UserModel */
        readonly UserModel: {
            /** Display Name */
            readonly display_name: string;
            /** Enabled */
            readonly enabled: boolean;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            /** Role Ids */
            readonly role_ids: readonly string[];
            /** Username */
            readonly username: string;
            /** Version */
            readonly version: number;
        };
        /** UserPage */
        readonly UserPage: {
            /**
             * As Of
             * Format: date-time
             */
            readonly as_of: string;
            /** Business Timezone */
            readonly business_timezone: string;
            /** Items */
            readonly items: readonly components["schemas"]["UserModel"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
        /** UserPatch */
        readonly UserPatch: {
            /** Display Name */
            readonly display_name?: string | null;
            /** Enabled */
            readonly enabled?: boolean | null;
        };
        /** ValidationError */
        readonly ValidationError: {
            /** Context */
            readonly ctx?: Record<string, unknown>;
            /** Input */
            readonly input?: unknown;
            /** Location */
            readonly loc: readonly (string | number)[];
            /** Message */
            readonly msg: string;
            /** Error Type */
            readonly type: string;
        };
        /** WebhookAccepted */
        readonly WebhookAccepted: {
            /** Accepted Count */
            readonly accepted_count: number;
            /**
             * Batch Id
             * Format: uuid
             */
            readonly batch_id: string;
            /** Truncated Count */
            readonly truncated_count: number;
        };
        /** WindowInfo */
        readonly WindowInfo: {
            /**
             * Enabled
             * @default true
             */
            readonly enabled: boolean;
            /**
             * Ends At
             * Format: date-time
             */
            readonly ends_at: string;
            /**
             * Id
             * Format: uuid
             */
            readonly id: string;
            readonly matchers: components["schemas"]["WindowMatchers"];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Starts At
             * Format: date-time
             */
            readonly starts_at: string;
            /** Version */
            readonly version: number;
        };
        /** WindowInput */
        readonly WindowInput: {
            /**
             * Enabled
             * @default true
             */
            readonly enabled: boolean;
            /**
             * Ends At
             * Format: date-time
             */
            readonly ends_at: string;
            readonly matchers: components["schemas"]["WindowMatchers"];
            /**
             * Scope Id
             * Format: uuid
             */
            readonly scope_id: string;
            /**
             * Starts At
             * Format: date-time
             */
            readonly starts_at: string;
        };
        /** WindowMatchers */
        readonly WindowMatchers: {
            /**
             * All Scope
             * @default false
             */
            readonly all_scope: boolean;
            /** Resource Id */
            readonly resource_id?: string | null;
            /** Severity */
            readonly severity?: ("P1" | "P2" | "P3" | "P4") | null;
        };
        /** WindowPatch */
        readonly WindowPatch: {
            /** Enabled */
            readonly enabled?: boolean | null;
            /** Ends At */
            readonly ends_at?: string | null;
            readonly matchers?: components["schemas"]["WindowMatchers"] | null;
            /** Starts At */
            readonly starts_at?: string | null;
        };
        /** WindowsPage */
        readonly WindowsPage: {
            /** Items */
            readonly items: readonly components["schemas"]["WindowInfo"][];
            /** Page */
            readonly page: number;
            /** Page Size */
            readonly page_size: number;
            /** Total */
            readonly total: number;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
};
export type $defs = Record<string, never>;
export interface operations {
    readonly admin_list_audit_logs: {
        readonly parameters: {
            readonly query?: {
                readonly action?: string | null;
                readonly action_prefix?: string | null;
                readonly actor?: string | null;
                readonly end?: string | null;
                readonly object?: string | null;
                readonly object_id?: string | null;
                readonly page?: number;
                readonly page_size?: number;
                readonly request_id?: string | null;
                readonly result?: string | null;
                readonly scope_id?: string | null;
                readonly start?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AuditPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_get_audit_log: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly audit_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AuditModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_dead_letter_list: {
        readonly parameters: {
            readonly query?: {
                readonly cursor?: string | null;
                readonly limit?: number;
                readonly scope_id?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["DeadLetterPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly admin_dead_letter_replay: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly raw_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["DeadLetterReplay"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RawReplayAccepted"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly admin_ops_health: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AdminHealth"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly admin_run_log_list: {
        readonly parameters: {
            readonly query?: {
                readonly component?: string | null;
                readonly cursor?: string | null;
                readonly end?: string | null;
                readonly level?: string | null;
                readonly limit?: number;
                readonly request_id?: string | null;
                readonly start?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["LogEntryPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly admin_list_roles: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
                readonly search?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RolePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_create_role: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RoleCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RoleModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_get_role: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly role_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RoleModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_patch_role: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly role_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RolePatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RoleModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_set_role_scopes: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly role_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ScopeAssignment"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RoleModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_list_scopes: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
                readonly search?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ScopePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_create_scope: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ScopeCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ScopeModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_patch_scope: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly scope_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ScopePatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ScopeModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_settings_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AdminSettingsView"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly admin_settings_update: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["SettingsPatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AdminSettingsView"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly admin_settings_impact: {
        readonly parameters: {
            readonly query?: {
                readonly low_health_threshold?: number | null;
                readonly retention_days?: number | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["SettingsImpact"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly admin_list_users: {
        readonly parameters: {
            readonly query?: {
                readonly enabled?: boolean | null;
                readonly page?: number;
                readonly page_size?: number;
                readonly search?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["UserPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_create_user: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["UserCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["UserModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_get_user: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly user_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["UserModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_patch_user: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly user_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["UserPatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["UserModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_disable_user: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly user_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["DisableBody"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["UserModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_change_password: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly user_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["PasswordBody"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["UserModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly admin_set_user_roles: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly user_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RoleAssignment"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["UserModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    readonly alert_event_list: {
        readonly parameters: {
            readonly query?: {
                readonly assignee_id?: string | null;
                readonly closed_from?: string | null;
                readonly closed_to?: string | null;
                readonly created_from?: string | null;
                readonly created_severity?: string | null;
                readonly created_to?: string | null;
                readonly lifecycle?: string | null;
                readonly muted?: boolean | null;
                readonly node_id?: string | null;
                readonly owner_id?: string | null;
                readonly page?: number;
                readonly page_size?: number;
                readonly residual?: boolean | null;
                readonly resource_id?: string | null;
                readonly scope_id?: string | null;
                readonly search?: string | null;
                readonly severity?: string | null;
                readonly source?: string | null;
                readonly source_still_firing?: boolean | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventDetail"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_annotations: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertAnnotationModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_assign: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertAssignRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventDetail"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_claim: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertClaimRequest"] | null;
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventDetail"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_close: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertCloseRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventDetail"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_handover: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertHandoverRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventDetail"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_members: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertMemberPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_notes_list: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertNotePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_notes_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertNoteCreateRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertNoteCreated"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_notification_intents: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertNotificationIntentPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly preview_escalation: {
        readonly parameters: {
            readonly query?: {
                readonly scope_id?: string | null;
            };
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["StagePreview"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly manual_alert_recover: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventDetail"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_suggestions: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertSuggestionResponse"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_event_timeline: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly event_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertTimelinePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly manual_alert_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ManualInput"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertEventDetail"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly manual_targets: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly search?: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": readonly components["schemas"]["ManualTarget"][];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alert_quarantine_list: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["QuarantineRawPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly auth_csrf: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["CsrfModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            readonly 429: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly auth_login: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["LoginBody"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["PrincipalModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Validation Error */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Too Many Requests */
            readonly 429: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly auth_logout: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 204: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            readonly 429: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly auth_me: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["PrincipalModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Too Many Requests */
            readonly 429: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_channels: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": readonly components["schemas"]["ChannelInfo"][];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly configure_channel: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ChannelInput"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ChannelInfo"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly channel_test_send: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path: {
                readonly kind: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ChannelTestInput"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ChannelTestAccepted"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_contacts: {
        readonly parameters: {
            readonly query: {
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ContactsPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly configure_contact: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ContactInput"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ContactInfo"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly dashboard_summary: {
        readonly parameters: {
            readonly query: {
                readonly days?: number;
                readonly scope_id: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["DashboardSummary"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly inbox_list: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
                readonly unread?: boolean | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["InboxPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly inbox_mark: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly message_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["MarkRead"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ReadReceipt"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_list: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id?: string | null;
                readonly status?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertmanagerPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertmanagerWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertmanagerCreated"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertmanagerModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_patch: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertmanagerPatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertmanagerModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_config_template: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ConfigTemplateModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_bind_prometheus: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["PrometheusBindingWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertmanagerModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_rotate_token: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RotateTokenRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RotateTokenResult"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_create_test_receipt: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["TestReceiptWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TestReceiptAccepted"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_list_test_receipts: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TestReceiptPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_webhook: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly am_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["WebhookAccepted"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Request Entity Too Large */
            readonly 413: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly alertmanager_replay_raw: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly raw_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RawReplayResult"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_list_prometheus: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id?: string | null;
                readonly status?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["IntegrationPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_create_prometheus: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["IntegrationWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["IntegrationModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_get_prometheus: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["IntegrationModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_patch_prometheus: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["IntegrationPatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["IntegrationModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_bind_alertmanagers: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["AlertmanagerBindingWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["PromBindingResult"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_check_prometheus: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["CheckRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["CheckResultModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_publish_prometheus: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["PublishRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["IntegrationModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_list_targets: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TargetPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_create_target: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["TargetWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TargetModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly integration_create_mapping: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly prom_id: string;
                readonly target_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["MappingWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MappingCreated"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly maintenance_window_list: {
        readonly parameters: {
            readonly query: {
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id: string;
                readonly state?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MaintenanceWindowPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly maintenance_window_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["MaintenanceWindowCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MaintenanceAccepted"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly maintenance_window_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly window_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MaintenanceWindow"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly maintenance_window_end: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path: {
                readonly window_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["MaintenanceEnd"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MaintenanceAccepted"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly maintenance_window_retry: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path: {
                readonly window_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["MaintenanceRetry"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MaintenanceAccepted"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly maintenance_window_preview: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["MaintenancePreviewRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MaintenancePreview"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_jobs: {
        readonly parameters: {
            readonly query?: {
                readonly event_id?: string | null;
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id?: string | null;
                readonly stage?: string | null;
                readonly status?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_reconcile: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path: {
                readonly job_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["Reconcile"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationJob"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_retry: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path: {
                readonly job_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["Retry"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 202: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationJob"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_policy_list_scoped: {
        readonly parameters: {
            readonly query?: {
                readonly scope_id?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": readonly components["schemas"]["NotificationPolicyState"][];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_policy_draft: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["Preflight"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["PolicyDraft"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_policy_get_scoped: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly policy_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationPolicyState"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_policy_disable: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly policy_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationPolicyState"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_policy_enable: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly policy_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationPolicyState"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_policy_validate: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly policy_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationPolicyValidate"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_preflight: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["Preflight"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["CheckResult"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly notification_policy_draft_scoped: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["NotificationPolicyDraft"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NotificationPolicyCreated"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly window_list: {
        readonly parameters: {
            readonly query: {
                readonly active?: boolean | null;
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["WindowsPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly window_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header: {
                readonly "Idempotency-Key": string;
            };
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["WindowInput"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["WindowInfo"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly window_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly window_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["WindowInfo"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly window_disable: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly window_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 204: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly window_patch: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly window_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["WindowPatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["WindowInfo"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly release_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly release_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ReleaseModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly release_reconcile: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly release_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ReconcileRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ReleaseModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly report_alerts: {
        readonly parameters: {
            readonly query: {
                readonly end: string;
                readonly group_by?: string | null;
                readonly group_id?: string | null;
                readonly resource_id?: string | null;
                readonly scope_id: string;
                readonly severity?: string | null;
                readonly start: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["AlertReport"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly report_alerts_drilldown: {
        readonly parameters: {
            readonly query: {
                readonly end: string;
                readonly group_id?: string | null;
                readonly metric: string;
                readonly page?: number;
                readonly page_size?: number;
                readonly reason?: string | null;
                readonly resource_id?: string | null;
                readonly scope_id: string;
                readonly severity?: string | null;
                readonly start: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ReportDrillPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly report_raw_deliveries: {
        readonly parameters: {
            readonly query: {
                readonly bucket?: string | null;
                readonly cursor?: string | null;
                readonly end: string;
                readonly limit?: number;
                readonly scope_id: string;
                readonly start: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RawDeliveryPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_group_list: {
        readonly parameters: {
            readonly query: {
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id: string;
                readonly search?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceGroupPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_group_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ResourceGroupCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceGroup"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_group_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly group_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceGroup"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_group_delete: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly group_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 204: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_group_patch: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly group_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ResourceGroupPatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceGroup"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_list: {
        readonly parameters: {
            readonly query?: {
                readonly environment?: string | null;
                readonly group_id?: string | null;
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id?: string | null;
                readonly search?: string | null;
                readonly sort?: string;
                readonly status?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourcePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ResourceWrite"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly resource_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_delete: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly resource_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 204: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_patch: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly resource_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["ResourcePatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_metrics: {
        readonly parameters: {
            readonly query: {
                readonly end?: string | null;
                readonly metric: string;
                readonly mode?: string;
                readonly start?: string | null;
                readonly step?: number | null;
            };
            readonly header?: never;
            readonly path: {
                readonly resource_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["MetricSeriesModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_refresh: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly resource_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ResourceModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly resource_refresh_batch: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RefreshRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RefreshResultModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_list: {
        readonly parameters: {
            readonly query?: {
                readonly enabled?: boolean | null;
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id?: string | null;
                readonly search?: string | null;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RulePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RuleDraft"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RuleModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RuleModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_patch: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RulePatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RuleModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_diff: {
        readonly parameters: {
            readonly query: {
                readonly left: string;
                readonly right: string;
            };
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RuleDiffModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_publish: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RulePublishRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ReleaseModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_release_list: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ReleasePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_rollback: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RuleRollbackRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ReleaseModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_version_list: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RuleVersionPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_version_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly rule_id: string;
                readonly version_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RuleVersionModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly rule_preview: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["RulePreviewRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["RulePreviewModel"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Bad Gateway */
            readonly 502: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Service Unavailable */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_list: {
        readonly parameters: {
            readonly query: {
                readonly page?: number;
                readonly page_size?: number;
                readonly scope_id: string;
            };
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TopologyPage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["TopologyCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["Topology"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_get: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["Topology"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_delete: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 204: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_update: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["TopologyRename"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["Topology"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_edge_list: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["EdgePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_edge_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["EdgeCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TopologyEdge"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_edge_delete: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly edge_id: string;
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 204: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_edge_update: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly edge_id: string;
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["EdgePatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TopologyEdge"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_node_list: {
        readonly parameters: {
            readonly query?: {
                readonly page?: number;
                readonly page_size?: number;
            };
            readonly header?: never;
            readonly path: {
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["NodePage"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_node_create: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly graph_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["NodeCreate"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 201: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TopologyNode"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_node_delete: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly graph_id: string;
                readonly node_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 204: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_node_update: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: {
                readonly "If-Match"?: string | null;
            };
            readonly path: {
                readonly graph_id: string;
                readonly node_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["NodePatch"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TopologyNode"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly topology_node_bind: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path: {
                readonly graph_id: string;
                readonly node_id: string;
            };
            readonly cookie?: never;
        };
        readonly requestBody: {
            readonly content: {
                readonly "application/json": components["schemas"]["BindRequest"];
            };
        };
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["TopologyNode"];
                };
            };
            /** @description Unauthorized */
            readonly 401: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Forbidden */
            readonly 403: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Not Found */
            readonly 404: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Conflict */
            readonly 409: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unprocessable Entity */
            readonly 422: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Precondition Required */
            readonly 428: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    readonly health_live: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description Successful Response */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HealthLive"];
                };
            };
        };
    };
    readonly health_ready: {
        readonly parameters: {
            readonly query?: never;
            readonly header?: never;
            readonly path?: never;
            readonly cookie?: never;
        };
        readonly requestBody?: never;
        readonly responses: {
            /** @description 数据库与 schema 可用 */
            readonly 200: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HealthReady"];
                };
            };
            /** @description 数据库或 schema 不可用 */
            readonly 503: {
                headers: {
                    readonly [name: string]: unknown;
                };
                content: {
                    readonly "application/json": components["schemas"]["HealthReady"];
                };
            };
        };
    };
}
