<?php
// Church Translate — languages on request: the store ask.php and publish.php share.
//
// asks.json, beside the caption store (and denied by .htaccess like it):
//   {"menu": {"at","on","speech","offer","names"} | null, "who": {"<phone>": ["<lang>", <at>]}}
//   menu   what the service offers, as Áron last said (publish.php, action "menu"):
//          on     the languages whose captions the website has now
//          speech those among them a phone can listen to
//          offer  the languages a reader may ask for
//          names  those languages' names in English
//          It counts for ASK_LIVE_S after Áron last sent it: a service that has ended, or
//          an Áron with requests switched off, offers nothing.
//   who    each phone's language: the one it reads, or the one it asks for. A phone says
//          it again every 20 s while its page is open; one silent for ASK_KEEP_S is gone.
//          The name is a random string the page made up: no address, nothing of the person.
//
// Only functions here: asked for directly, this file does nothing.
if (!defined('STORE_FILE')) { http_response_code(404); exit; }

if (!defined('ASKS_FILE'))    define('ASKS_FILE', dirname(STORE_FILE) . '/asks.json');
if (!defined('ASK_LIVE_S'))   define('ASK_LIVE_S', 60);
if (!defined('ASK_KEEP_S'))   define('ASK_KEEP_S', 90);
if (!defined('ASK_MAX_WHO'))  define('ASK_MAX_WHO', 500);    // phones counted at once
if (!defined('ASK_MAX_MENU')) define('ASK_MAX_MENU', 400);   // languages in a menu

// A list of language codes as Áron names them ("pt", "zh-hant"): clean, each once.
function ct_ask_codes($v, $max) {
    $out = [];
    if (!is_array($v)) return $out;
    foreach ($v as $c) {
        if (!is_string($c)) continue;
        $c = strtolower(trim($c));
        if (preg_match('/^[a-z]{2,3}(-[a-z0-9]{2,8})?$/', $c) && !in_array($c, $out, true)) $out[] = $c;
        if (count($out) >= $max) break;
    }
    return $out;
}

// The languages' names in English, as Áron has them: {"ksw": "S'gaw Karen"}. A phone
// names a language in that language where it can, and by this where it cannot.
function ct_ask_names($v, $codes) {
    $out = [];
    if (!is_array($v)) return $out;
    foreach ($codes as $c) {
        if (!isset($v[$c]) || !is_string($v[$c])) continue;
        $n = trim(preg_replace('/[\x00-\x1F\x7F<>]/u', '', $v[$c]) ?? '');
        if ($n !== '') $out[$c] = mb_substr($n, 0, 40);
    }
    return $out;
}

// Open the store under a lock. [handle, data], or [null, null] when it cannot be written.
function ct_asks_open() {
    $fp = @fopen(ASKS_FILE, 'c+');
    if (!$fp) return [null, null];
    flock($fp, LOCK_EX);
    $d = json_decode((string) stream_get_contents($fp), true);
    if (!is_array($d)) $d = [];
    if (!isset($d['menu']) || !is_array($d['menu'])) $d['menu'] = null;
    if (!isset($d['who']) || !is_array($d['who'])) $d['who'] = [];
    return [$fp, $d];
}

function ct_asks_close($fp, $data = null) {
    if ($data !== null) {
        rewind($fp);
        ftruncate($fp, 0);
        fwrite($fp, json_encode($data, JSON_UNESCAPED_UNICODE));
        fflush($fp);
    }
    flock($fp, LOCK_UN);
    fclose($fp);
}

// The menu while it counts, or null.
function ct_asks_menu($data, $now) {
    $m = $data['menu'];
    return is_array($m) && $now - (int) ($m['at'] ?? 0) <= ASK_LIVE_S ? $m : null;
}

// Forget the phones that have gone quiet.
function ct_asks_prune(&$data, $now) {
    foreach ($data['who'] as $id => $w) {
        if (!is_array($w) || count($w) < 2 || $now - (int) $w[1] > ASK_KEEP_S) unset($data['who'][$id]);
    }
}

// How many phones read or ask for each language: {"pt": 2, "en": 14}.
function ct_asks_count($data) {
    $n = [];
    foreach ($data['who'] as $w) {
        $l = (string) $w[0];
        $n[$l] = ($n[$l] ?? 0) + 1;
    }
    return $n;
}
