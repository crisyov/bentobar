import android.content.ComponentName;
import android.media.MediaDescription;
import android.media.MediaMetadata;
import android.media.Rating;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Looper;

import java.lang.reflect.Method;
import java.util.List;
import java.util.Locale;

/**
 * Lightweight Android shell helper executed via app_process over ADB.
 * Controls active media sessions (Like, Seek, Shuffle, Repeat, Transport, Queue)
 * using android.permission.MEDIA_CONTENT_CONTROL held by com.android.shell.
 */
public final class BentoMediaAction {
    private static final String SHELL_PKG = "com.android.shell";

    private static final String[] IGNORE_KEYWORDS = new String[] {
        "dislike", "thumb_down", "thumbs_down", "thumbs down", "thumb down",
        "no me gusta", "radio", "shuffle", "aleatorio", "repeat", "repetir",
        "ban", "skip", "seek", "next", "prev", "queue", "cola"
    };

    private static final String[] UNLIKE_KEYWORDS = new String[] {
        "remove_from_collection", "remove_from_liked", "remove_thumb_up",
        "remove_thumbs_up", "unlike", "unfavorite", "eliminar de",
        "quitar de", "quitar me gusta", "remove from", "remove thumb",
        "ya te gusta", "saved", "guardado"
    };

    private static final String[] LIKE_KEYWORDS = new String[] {
        "add_to_collection", "add_to_liked", "thumb_up", "thumbs_up",
        "favorite", "agregar a", "añadir a", "anadir a", "add to",
        "thumbs up", "me gusta", "guardar en", "like"
    };

    private static final String[] SHUFFLE_KEYWORDS = new String[] {
        "shuffle", "aleatorio", "toggle_shuffle"
    };

    private static final String[] REPEAT_KEYWORDS = new String[] {
        "repeat", "repetir", "toggle_repeat"
    };

    private static final class LikeMatch {
        final PlaybackState.CustomAction action;
        final boolean currentlyLiked;

        LikeMatch(PlaybackState.CustomAction action, boolean currentlyLiked) {
            this.action = action;
            this.currentlyLiked = currentlyLiked;
        }
    }

    public static void main(String[] args) {
        String command = (args != null && args.length > 0) ? args[0].trim() : "inspect";
        String arg1 = (args != null && args.length > 1) ? args[1].trim() : "";

        try {
            if (Looper.getMainLooper() == null) {
                Looper.prepareMainLooper();
            }
        } catch (Throwable ignored) {
        }

        try {
            Object sessionManager = getSessionManager();
            if (sessionManager == null) {
                System.out.println("ERR no_session_manager");
                System.exit(1);
                return;
            }

            List<?> tokens = getSessionTokens(sessionManager);
            if (tokens == null || tokens.isEmpty()) {
                System.out.println("ERR no_sessions");
                System.exit(1);
                return;
            }

            String targetPkg = "inspect".equalsIgnoreCase(command)
                ? arg1.toLowerCase(Locale.ROOT)
                : "";

            Object bestCtrl = null;
            String bestPkg = "";
            PlaybackState bestState = null;
            int bestScore = -1;

            for (Object tokenObj : tokens) {
                if (!(tokenObj instanceof MediaSession.Token)) {
                    continue;
                }
                Object ctrl = getControllerFromToken((MediaSession.Token) tokenObj);
                if (ctrl == null) {
                    continue;
                }
                String pkg = safeString(invokeNoArg(ctrl, "getPackageName"));
                PlaybackState pb = safePlaybackState(ctrl);
                int st = (pb != null) ? pb.getState() : 0;

                int score = 0;
                if (st == PlaybackState.STATE_PLAYING) {
                    score = 30;
                } else if (st == PlaybackState.STATE_PAUSED) {
                    score = 20;
                } else if (st != PlaybackState.STATE_NONE && st != PlaybackState.STATE_STOPPED) {
                    score = 10;
                } else {
                    score = 1;
                }
                if (!targetPkg.isEmpty() && pkg.toLowerCase(Locale.ROOT).equals(targetPkg)) {
                    score += 100;
                }
                if (score > bestScore) {
                    bestScore = score;
                    bestCtrl = ctrl;
                    bestPkg = pkg;
                    bestState = pb;
                }
            }

            if (bestCtrl == null) {
                System.out.println("ERR no_active_controller");
                System.exit(1);
                return;
            }

            int ratingType = safeInt(invokeNoArg(bestCtrl, "getRatingType"), 0);
            MediaMetadata meta = safeMetadata(bestCtrl);
            LikeMatch match = findLikeCustomAction(bestState);
            boolean canRate = (ratingType == Rating.RATING_HEART || ratingType == Rating.RATING_THUMB_UP_DOWN);

            if ("inspect".equalsIgnoreCase(command)) {
                printInspect(bestCtrl, bestPkg, bestState, ratingType, meta, match, canRate);
                return;
            }

            if ("toggle_like".equalsIgnoreCase(command)) {
                if (match != null) {
                    Bundle extras = match.action.getExtras();
                    if (extras == null) {
                        extras = new Bundle();
                    }
                    String actId = match.action.getAction();
                    boolean sent = sendCustomAction(bestCtrl, actId, extras);
                    if (!sent) {
                        System.out.println("ERR send_custom_action_failed pkg=" + bestPkg + " action=" + actId);
                        System.exit(1);
                        return;
                    }
                    boolean newLiked = !match.currentlyLiked;
                    System.out.println(
                        "OK pkg=" + bestPkg
                        + " method=custom_action"
                        + " action=" + actId
                        + " prev_liked=" + match.currentlyLiked
                        + " new_liked=" + newLiked
                    );
                    return;
                }

                if (canRate) {
                    boolean prevLiked = isMetadataLiked(meta, ratingType);
                    Rating newRating = (ratingType == Rating.RATING_HEART)
                        ? Rating.newHeartRating(!prevLiked)
                        : Rating.newThumbRating(!prevLiked);
                    boolean sent = sendRate(bestCtrl, newRating);
                    if (!sent) {
                        System.out.println("ERR send_rate_failed pkg=" + bestPkg);
                        System.exit(1);
                        return;
                    }
                    System.out.println(
                        "OK pkg=" + bestPkg
                        + " method=rating"
                        + " prev_liked=" + prevLiked
                        + " new_liked=" + (!prevLiked)
                    );
                    return;
                }

                System.out.println("ERR no_like_action pkg=" + bestPkg);
                System.exit(1);
                return;
            }

            if ("seek".equalsIgnoreCase(command)) {
                long posMs = 0L;
                try {
                    posMs = Math.max(0L, Long.parseLong(arg1));
                } catch (Throwable t) {
                    System.out.println("ERR invalid_seek_pos");
                    System.exit(1);
                    return;
                }
                if (invokeLongAction(bestCtrl, "seekTo", posMs)) {
                    System.out.println("OK pkg=" + bestPkg + " method=seek pos_ms=" + posMs);
                    return;
                }
                System.out.println("ERR seek_failed pkg=" + bestPkg);
                System.exit(1);
                return;
            }

            if ("toggle_shuffle".equalsIgnoreCase(command)) {
                PlaybackState.CustomAction shuffleAct = findCustomActionByKeywords(bestState, SHUFFLE_KEYWORDS);
                if (shuffleAct != null) {
                    Bundle extras = shuffleAct.getExtras();
                    if (extras == null) {
                        extras = new Bundle();
                    }
                    if (sendCustomAction(bestCtrl, shuffleAct.getAction(), extras)) {
                        System.out.println("OK pkg=" + bestPkg + " method=shuffle action=" + shuffleAct.getAction());
                        return;
                    }
                }
                int curMode = safeInt(invokeNoArg(bestCtrl, "getShuffleMode"), 0);
                int nextMode = (curMode == 0) ? 1 : 0;
                if (invokeIntAction(bestCtrl, "setShuffleMode", nextMode)) {
                    System.out.println("OK pkg=" + bestPkg + " method=shuffle mode=" + nextMode);
                    return;
                }
                System.out.println("ERR shuffle_failed pkg=" + bestPkg);
                System.exit(1);
                return;
            }

            if ("toggle_repeat".equalsIgnoreCase(command)) {
                PlaybackState.CustomAction repeatAct = findCustomActionByKeywords(bestState, REPEAT_KEYWORDS);
                if (repeatAct != null) {
                    Bundle extras = repeatAct.getExtras();
                    if (extras == null) {
                        extras = new Bundle();
                    }
                    if (sendCustomAction(bestCtrl, repeatAct.getAction(), extras)) {
                        System.out.println("OK pkg=" + bestPkg + " method=repeat action=" + repeatAct.getAction());
                        return;
                    }
                }
                int curMode = safeInt(invokeNoArg(bestCtrl, "getRepeatMode"), 0);
                int nextMode = (curMode == 0) ? 2 : ((curMode == 2) ? 1 : 0);
                if (invokeIntAction(bestCtrl, "setRepeatMode", nextMode)) {
                    System.out.println("OK pkg=" + bestPkg + " method=repeat mode=" + nextMode);
                    return;
                }
                System.out.println("ERR repeat_failed pkg=" + bestPkg);
                System.exit(1);
                return;
            }

            if ("transport".equalsIgnoreCase(command)) {
                String tAct = arg1.toLowerCase(Locale.ROOT);
                String methodName = "";
                if ("play".equals(tAct)) methodName = "play";
                else if ("pause".equals(tAct)) methodName = "pause";
                else if ("next".equals(tAct)) methodName = "next";
                else if ("previous".equals(tAct) || "prev".equals(tAct)) methodName = "previous";
                else {
                    System.out.println("ERR unknown_transport action=" + tAct);
                    System.exit(1);
                    return;
                }
                if (invokeTransport(bestCtrl, methodName)) {
                    System.out.println("OK pkg=" + bestPkg + " method=transport action=" + methodName);
                    return;
                }
                System.out.println("ERR transport_failed pkg=" + bestPkg + " action=" + methodName);
                System.exit(1);
                return;
            }

            if ("queue".equalsIgnoreCase(command)) {
                List<?> queue = getQueueList(bestCtrl);
                if (queue == null || queue.isEmpty()) {
                    System.out.println("QUEUE_EMPTY");
                    return;
                }
                long activeId = (bestState != null) ? bestState.getActiveQueueItemId() : -1L;
                int startIdx = 0;
                if (activeId >= 0L) {
                    for (int i = 0; i < queue.size(); i++) {
                        Object obj = queue.get(i);
                        if (obj instanceof MediaSession.QueueItem) {
                            if (((MediaSession.QueueItem) obj).getQueueId() == activeId) {
                                startIdx = i;
                                break;
                            }
                        }
                    }
                }
                int limit = Math.min(queue.size(), startIdx + 20);
                for (int i = startIdx; i < limit; i++) {
                    Object obj = queue.get(i);
                    if (!(obj instanceof MediaSession.QueueItem)) {
                        continue;
                    }
                    MediaSession.QueueItem qi = (MediaSession.QueueItem) obj;
                    long qid = qi.getQueueId();
                    int isAct = (qid == activeId) ? 1 : 0;
                    MediaDescription desc = qi.getDescription();
                    String title = sanitize(desc != null ? safeString(desc.getTitle()) : "");
                    String sub = sanitize(desc != null ? safeString(desc.getSubtitle()) : "");
                    System.out.println("QITEM\t" + qid + "\t" + isAct + "\t" + title + "\t" + sub);
                }
                return;
            }

            if ("play_queue_item".equalsIgnoreCase(command)) {
                long qid = -1L;
                try {
                    qid = Long.parseLong(arg1);
                } catch (Throwable t) {
                    System.out.println("ERR invalid_queue_id");
                    System.exit(1);
                    return;
                }
                if (invokeLongAction(bestCtrl, "skipToQueueItem", qid)) {
                    System.out.println("OK pkg=" + bestPkg + " method=queue_item id=" + qid);
                    return;
                }
                System.out.println("ERR skip_to_queue_item_failed pkg=" + bestPkg);
                System.exit(1);
                return;
            }

            System.out.println("ERR unknown_command cmd=" + command);
            System.exit(1);
        } catch (Throwable t) {
            System.out.println("ERR exception=" + t.getClass().getName() + ":" + String.valueOf(t.getMessage()));
            t.printStackTrace(System.err);
            System.exit(1);
        }
    }

    private static void printInspect(
        Object ctrl,
        String pkg,
        PlaybackState state,
        int ratingType,
        MediaMetadata meta,
        LikeMatch match,
        boolean canRate
    ) {
        int st = (state != null) ? state.getState() : 0;
        long mask = (state != null) ? state.getActions() : 0L;
        long activeQid = (state != null) ? state.getActiveQueueItemId() : -1L;
        List<?> queue = getQueueList(ctrl);
        int qSize = (queue != null) ? queue.size() : 0;
        boolean canLike = (match != null) || canRate;
        boolean liked = (match != null) ? match.currentlyLiked : (canRate && isMetadataLiked(meta, ratingType));
        System.out.println("PKG=" + pkg);
        System.out.println("STATE=" + st);
        System.out.println("RATING_TYPE=" + ratingType);
        System.out.println("ACTIONS_MASK=" + mask);
        System.out.println("QUEUE_SIZE=" + qSize);
        System.out.println("ACTIVE_QUEUE_ID=" + activeQid);
        System.out.println("CAN_LIKE=" + canLike);
        System.out.println("LIKED=" + liked);
        if (meta != null) {
            Rating ur = meta.getRating(MediaMetadata.METADATA_KEY_USER_RATING);
            System.out.println("USER_RATING=" + (ur != null ? ("rated=" + ur.isRated() + ",heart=" + ur.hasHeart() + ",thumbUp=" + ur.isThumbUp()) : "null"));
        }
        if (state != null && state.getCustomActions() != null) {
            for (PlaybackState.CustomAction ca : state.getCustomActions()) {
                System.out.println("ACTION id=" + ca.getAction() + " name=" + String.valueOf(ca.getName()));
            }
        }
        if (match != null) {
            System.out.println("MATCHED_ACTION=" + match.action.getAction() + " CURRENTLY_LIKED=" + match.currentlyLiked);
        }
    }

    private static PlaybackState.CustomAction findCustomActionByKeywords(PlaybackState state, String[] keywords) {
        if (state == null || state.getCustomActions() == null) {
            return null;
        }
        for (PlaybackState.CustomAction ca : state.getCustomActions()) {
            if (ca == null) continue;
            String combined = (safeString(ca.getAction()) + " " + safeString(ca.getName())).toLowerCase(Locale.ROOT);
            if (containsAny(combined, keywords)) {
                return ca;
            }
        }
        return null;
    }

    private static LikeMatch findLikeCustomAction(PlaybackState state) {
        if (state == null) {
            return null;
        }
        List<PlaybackState.CustomAction> actions = state.getCustomActions();
        if (actions == null || actions.isEmpty()) {
            return null;
        }
        for (PlaybackState.CustomAction ca : actions) {
            if (ca == null) {
                continue;
            }
            String id = safeString(ca.getAction()).toLowerCase(Locale.ROOT);
            String name = safeString(ca.getName()).toLowerCase(Locale.ROOT);
            String combined = id + " " + name;

            if (containsAny(combined, IGNORE_KEYWORDS)) {
                continue;
            }
            if (containsAny(combined, UNLIKE_KEYWORDS)) {
                return new LikeMatch(ca, true);
            }
            if (containsAny(combined, LIKE_KEYWORDS)) {
                return new LikeMatch(ca, false);
            }
        }
        return null;
    }

    private static boolean containsAny(String haystack, String[] needles) {
        for (String n : needles) {
            if (haystack.contains(n)) {
                return true;
            }
        }
        return false;
    }

    private static boolean isMetadataLiked(MediaMetadata meta, int ratingType) {
        if (meta == null) {
            return false;
        }
        Rating ur = meta.getRating(MediaMetadata.METADATA_KEY_USER_RATING);
        if (ur == null || !ur.isRated()) {
            return false;
        }
        if (ratingType == Rating.RATING_HEART) {
            return ur.hasHeart();
        }
        if (ratingType == Rating.RATING_THUMB_UP_DOWN) {
            return ur.isThumbUp();
        }
        return false;
    }

    private static Object getSessionManager() throws Exception {
        Class<?> smClass = Class.forName("android.os.ServiceManager");
        Method getService = smClass.getMethod("getService", String.class);
        IBinder binder = (IBinder) getService.invoke(null, "media_session");
        if (binder == null) {
            return null;
        }
        Class<?> stubClass = Class.forName("android.media.session.ISessionManager$Stub");
        Method asInterface = stubClass.getMethod("asInterface", IBinder.class);
        return asInterface.invoke(null, binder);
    }

    private static List<?> getSessionTokens(Object sessionManager) {
        int[] userIds = new int[] { 0, -2 };
        for (Method m : sessionManager.getClass().getMethods()) {
            if (!"getSessions".equals(m.getName())) {
                continue;
            }
            Class<?>[] params = m.getParameterTypes();
            if (params.length == 2 && params[0] == ComponentName.class && params[1] == int.class) {
                for (int uid : userIds) {
                    try {
                        Object res = m.invoke(sessionManager, null, uid);
                        if (res instanceof List) {
                            List<?> list = (List<?>) res;
                            if (!list.isEmpty()) {
                                return list;
                            }
                        }
                    } catch (Throwable ignored) {
                    }
                }
            }
        }
        return null;
    }

    private static Object getControllerFromToken(MediaSession.Token token) {
        try {
            Method getBinder = MediaSession.Token.class.getMethod("getBinder");
            return getBinder.invoke(token);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static List<?> getQueueList(Object ctrl) {
        Object res = invokeNoArg(ctrl, "getQueue");
        if (res == null) {
            return null;
        }
        if (res instanceof List) {
            return (List<?>) res;
        }
        try {
            Method getList = res.getClass().getMethod("getList");
            Object listObj = getList.invoke(res);
            if (listObj instanceof List) {
                return (List<?>) listObj;
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static PlaybackState safePlaybackState(Object ctrl) {
        Object res = invokeNoArg(ctrl, "getPlaybackState");
        return (res instanceof PlaybackState) ? (PlaybackState) res : null;
    }

    private static MediaMetadata safeMetadata(Object ctrl) {
        Object res = invokeNoArg(ctrl, "getMetadata");
        return (res instanceof MediaMetadata) ? (MediaMetadata) res : null;
    }

    private static Object invokeNoArg(Object target, String name) {
        try {
            Method m = target.getClass().getMethod(name);
            return m.invoke(target);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static boolean invokeLongAction(Object ctrl, String methodName, long value) {
        for (Method m : ctrl.getClass().getMethods()) {
            if (!methodName.equals(m.getName())) {
                continue;
            }
            Class<?>[] p = m.getParameterTypes();
            try {
                if (p.length == 2 && p[0] == String.class && p[1] == long.class) {
                    m.invoke(ctrl, SHELL_PKG, value);
                    return true;
                }
                if (p.length == 1 && p[0] == long.class) {
                    m.invoke(ctrl, value);
                    return true;
                }
            } catch (Throwable t) {
                t.printStackTrace(System.err);
            }
        }
        return false;
    }

    private static boolean invokeIntAction(Object ctrl, String methodName, int value) {
        for (Method m : ctrl.getClass().getMethods()) {
            if (!methodName.equals(m.getName())) {
                continue;
            }
            Class<?>[] p = m.getParameterTypes();
            try {
                if (p.length == 2 && p[0] == String.class && p[1] == int.class) {
                    m.invoke(ctrl, SHELL_PKG, value);
                    return true;
                }
                if (p.length == 1 && p[0] == int.class) {
                    m.invoke(ctrl, value);
                    return true;
                }
            } catch (Throwable t) {
                t.printStackTrace(System.err);
            }
        }
        return false;
    }

    private static boolean invokeTransport(Object ctrl, String methodName) {
        for (Method m : ctrl.getClass().getMethods()) {
            if (!methodName.equals(m.getName())) {
                continue;
            }
            Class<?>[] p = m.getParameterTypes();
            try {
                if (p.length == 1 && p[0] == String.class) {
                    m.invoke(ctrl, SHELL_PKG);
                    return true;
                }
                if (p.length == 0) {
                    m.invoke(ctrl);
                    return true;
                }
            } catch (Throwable t) {
                t.printStackTrace(System.err);
            }
        }
        return false;
    }

    private static boolean sendCustomAction(Object ctrl, String action, Bundle extras) {
        for (Method m : ctrl.getClass().getMethods()) {
            if (!"sendCustomAction".equals(m.getName())) {
                continue;
            }
            Class<?>[] p = m.getParameterTypes();
            try {
                if (p.length == 3 && p[0] == String.class && p[1] == String.class && p[2] == Bundle.class) {
                    m.invoke(ctrl, SHELL_PKG, action, extras);
                    return true;
                }
                if (p.length == 2 && p[0] == String.class && p[1] == Bundle.class) {
                    m.invoke(ctrl, action, extras);
                    return true;
                }
                if (p.length == 4 && p[0] == String.class && p[1] == String.class && p[2] == String.class && p[3] == Bundle.class) {
                    m.invoke(ctrl, SHELL_PKG, null, action, extras);
                    return true;
                }
            } catch (Throwable t) {
                t.printStackTrace(System.err);
            }
        }
        return false;
    }

    private static boolean sendRate(Object ctrl, Rating rating) {
        for (Method m : ctrl.getClass().getMethods()) {
            if (!"rate".equals(m.getName())) {
                continue;
            }
            Class<?>[] p = m.getParameterTypes();
            try {
                if (p.length == 2 && p[0] == String.class && p[1] == Rating.class) {
                    m.invoke(ctrl, SHELL_PKG, rating);
                    return true;
                }
                if (p.length == 1 && p[0] == Rating.class) {
                    m.invoke(ctrl, rating);
                    return true;
                }
            } catch (Throwable t) {
                t.printStackTrace(System.err);
            }
        }
        return false;
    }

    private static String sanitize(String s) {
        if (s == null) return "";
        return s.replace('\t', ' ').replace('\r', ' ').replace('\n', ' ').trim();
    }

    private static String safeString(Object val) {
        return (val != null) ? String.valueOf(val) : "";
    }

    private static int safeInt(Object val, int fallback) {
        if (val instanceof Number) {
            return ((Number) val).intValue();
        }
        return fallback;
    }
}
