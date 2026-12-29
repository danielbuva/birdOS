/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * In place of libcurl and rcheevos, for the test of the achievements app's own
 * files (achievements.c): a site that always answers, and says yes. Just the
 * names that apps/achievements uses. The real ones run in test-achievements.py. */
#ifndef DAMAGED_SITE_H
#define DAMAGED_SITE_H
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* What the site has as unlocked, the same list for every game. Shared, so that it
 * still knows after the program has ended. */
static struct { uint32_t count, id[256]; } *site;

typedef void CURL;
typedef int CURLcode;
typedef long curl_off_t;
enum { CURLE_OK, CURLOPT_URL, CURLOPT_POSTFIELDS, CURLOPT_USERAGENT, CURLOPT_WRITEFUNCTION, CURLOPT_WRITEDATA,
       CURLOPT_HEADERFUNCTION, CURLOPT_XFERINFOFUNCTION, CURLOPT_NOPROGRESS, CURLOPT_NOSIGNAL, CURLOPT_CONNECTTIMEOUT,
       CURLOPT_TIMEOUT, CURLOPT_ACCEPT_ENCODING, CURLINFO_RESPONSE_CODE };
static void *site_body;
static size_t (*site_take)(char *, size_t, size_t, void *);
static size_t (*site_date)(char *, size_t, size_t, void *);
static inline CURL *curl_easy_init(void) { return &site_body; }
static inline time_t curl_getdate(const char *text, void *unused) { return 1798400000; }
#define curl_easy_setopt(web, what, value) ((what) == CURLOPT_WRITEDATA ? (void)(site_body = (void *)(intptr_t)(value)) : \
    (what) == CURLOPT_WRITEFUNCTION ? (void)(site_take = (void *)(intptr_t)(value)) : \
    (what) == CURLOPT_HEADERFUNCTION ? (void)(site_date = (void *)(intptr_t)(value)) : (void)0)
static inline CURLcode curl_easy_perform(CURL *web)
{
    char date[] = "date: x", body[] = "{}";
    site_date(date, 1, 7, NULL);
    site_take(body, 1, 2, site_body);
    return CURLE_OK;
}
#define curl_easy_getinfo(web, what, to) (*(to) = 200)

enum { RC_OK, RC_NOT_FOUND, RC_INVALID_CREDENTIALS, RC_EXPIRED_TOKEN, RC_ACHIEVEMENT_CATEGORY_CORE = 3,
       RC_API_SERVER_RESPONSE_RETRYABLE_CLIENT_ERROR = -2 };
typedef struct { const char *url, *post_data; } rc_api_request_t;
typedef struct { const char *host; } rc_api_host_t;
typedef struct { const char *body; size_t body_length; int http_status_code; } rc_api_server_response_t;
typedef struct { int succeeded; const char *error_message; } rc_api_response_t;
typedef void (*rc_client_server_callback_t)(const rc_api_server_response_t *, void *);
typedef struct { const char *username, *api_token, *game_hash; } rc_api_fetch_game_sets_request_t;
typedef struct { const char *username, *api_token; uint32_t game_id; int hardcore; } rc_api_fetch_user_unlocks_request_t;
typedef struct { const char *username, *api_token, *game_hash; uint32_t achievement_id; int hardcore;
                 uint32_t seconds_since_unlock; } rc_api_award_achievement_request_t;
typedef struct { const char *username, *password; } rc_api_login_request_t;
typedef struct { uint32_t id; int category; } rc_api_achievement_definition_t;
struct site_set { uint32_t num_achievements; rc_api_achievement_definition_t *achievements; };
typedef struct { rc_api_response_t response; uint32_t id, num_sets; struct site_set *sets; } rc_api_fetch_game_sets_response_t;
typedef struct { rc_api_response_t response; uint32_t num_achievement_ids, *achievement_ids; } rc_api_fetch_user_unlocks_response_t;
typedef struct { rc_api_response_t response; uint32_t awarded_achievement_id, new_player_score, new_player_score_softcore;
               } rc_api_award_achievement_response_t;
typedef struct { rc_api_response_t response; const char *username, *api_token; uint32_t score, score_softcore;
               } rc_api_login_response_t;
static uint32_t site_award;
#define SITE_INIT(name) static inline int rc_api_init_##name##_request_hosted(rc_api_request_t *r, \
        const rc_api_##name##_request_t *p, const rc_api_host_t *host) { r->url = r->post_data = ""; return RC_OK; } \
    static inline void rc_api_destroy_##name##_response(rc_api_##name##_response_t *r) { }
SITE_INIT(fetch_game_sets)
SITE_INIT(fetch_user_unlocks)
SITE_INIT(login)
static inline int rc_api_init_award_achievement_request_hosted(rc_api_request_t *r, const rc_api_award_achievement_request_t *p,
                                                               const rc_api_host_t *host)
{
    r->url = r->post_data = "";
    site_award = p->achievement_id;
    return RC_OK;
}
static inline void rc_api_destroy_award_achievement_response(rc_api_award_achievement_response_t *r) { }
static inline void rc_api_destroy_request(rc_api_request_t *r) { }
static inline int rc_api_process_fetch_game_sets_server_response(rc_api_fetch_game_sets_response_t *r, const rc_api_server_response_t *a)
{
    static rc_api_achievement_definition_t one = { 5, RC_ACHIEVEMENT_CATEGORY_CORE };
    static struct site_set set = { 1, &one };
    *r = (rc_api_fetch_game_sets_response_t){ { 1, NULL }, 7, 1, &set };
    return RC_OK;
}
static inline int rc_api_process_fetch_user_unlocks_server_response(rc_api_fetch_user_unlocks_response_t *r, const rc_api_server_response_t *a)
{
    *r = (rc_api_fetch_user_unlocks_response_t){ { 1, NULL }, site->count, site->id };
    return RC_OK;
}
static inline int rc_api_process_award_achievement_server_response(rc_api_award_achievement_response_t *r, const rc_api_server_response_t *a)
{
    *r = (rc_api_award_achievement_response_t){ { 1, NULL }, site_award, 1, 2 };
    for (uint32_t i = 0; i < site->count; i++)
        if (site->id[i] == site_award)
            return RC_OK;
    if (site->count < 256)
        site->id[site->count++] = site_award;
    return RC_OK;
}
static inline int rc_api_process_login_server_response(rc_api_login_response_t *r, const rc_api_server_response_t *a)
{
    *r = (rc_api_login_response_t){ { 0, "no" }, NULL, NULL, 0, 0 };
    return RC_INVALID_CREDENTIALS;
}

typedef struct { int unused; } rc_hash_iterator_t;
enum { RC_CONSOLE_PLAYSTATION = 1, RC_CONSOLE_SATURN, RC_CONSOLE_DREAMCAST, RC_CONSOLE_SEGA_CD, RC_CONSOLE_PC_ENGINE_CD,
       RC_CONSOLE_NEO_GEO_CD };
#endif
