import android.content.ComponentName;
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
 * Inspects active media sessions and toggles Like / Save (Spotify, YouTube Music, etc.)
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
        String targetPkg = (args != null && args.length > 1) ? args[1].trim().toLowerCase(Locale.ROOT) : "";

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
                printInspect(bestPkg, bestState, ratingType, meta, match, canRate);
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

            System.out.println("ERR unknown_command cmd=" + command);
            System.exit(1);
        } catch (Throwable t) {
            System.out.println("ERR exception=" + t.getClass().getName() + ":" + String.valueOf(t.getMessage()));
            t.printStackTrace(System.err);
            System.exit(1);
        }
    }

    private static void printInspect(
        String pkg,
        PlaybackState state,
        int ratingType,
        MediaMetadata meta,
        LikeMatch match,
        boolean canRate
    ) {
        int st = (state != null) ? state.getState() : 0;
        boolean canLike = (match != null) || canRate;
        boolean liked = (match != null) ? match.currentlyLiked : (canRate && isMetadataLiked(meta, ratingType));
        System.out.println("PKG=" + pkg);
        System.out.println("STATE=" + st);
        System.out.println("RATING_TYPE=" + ratingType);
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
