package com.climatehub.web;

import android.app.*;
import android.content.*;
import android.os.*;
import org.json.*;
import java.net.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;

/** User-visible, local-only continuous monitoring, independent of WebView. */
public final class MonitoringService extends Service {
    static final String PREFS="monitoring", STOP="com.climatehub.web.STOP_MONITORING";
    static final String CHANNEL="climate_monitoring", ALERTS="climate_alerts";
    static final int NOTICE=100;
    static volatile boolean running=false;
    static volatile String status="Stopped";
    private final ScheduledExecutorService worker=Executors.newSingleThreadScheduledExecutor();
    private volatile int generation=0;
    private ScheduledFuture<?> task;
    private PowerManager.WakeLock wake;
    private volatile String host="";
    private NotificationManager nm;
    private volatile HttpURLConnection connection;
    static boolean privateIp(String s){
        if(s==null)return false;
        String[] a=s.split("\\.",-1); if(a.length!=4)return false;
        int[] p=new int[4]; try{for(int i=0;i<4;i++){if(!a[i].matches("0|[1-9][0-9]{0,2}"))return false;p[i]=Integer.parseInt(a[i]);if(p[i]>255)return false;}}catch(Exception e){return false;}
        return p[0]==10||(p[0]==172&&p[1]>=16&&p[1]<=31)||(p[0]==192&&p[1]==168);
    }
    static void channels(Context c){
        NotificationManager m=c.getSystemService(NotificationManager.class);
        NotificationChannel live=new NotificationChannel(CHANNEL,"Continuous climate monitoring",NotificationManager.IMPORTANCE_LOW);
        live.setDescription("Visible while Climate Hub monitors your local devices"); m.createNotificationChannel(live);
        NotificationChannel alerts=new NotificationChannel(ALERTS,"Climate warnings",NotificationManager.IMPORTANCE_HIGH);
        alerts.enableVibration(true);m.createNotificationChannel(alerts);
    }
    static PendingIntent launch(Context c){return PendingIntent.getActivity(c,0,new Intent(c,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);}
    private Notification ongoing(String text){
        PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,MonitoringService.class).setAction(STOP),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this,CHANNEL).setSmallIcon(android.R.drawable.ic_menu_compass).setContentTitle("Climate Hub · Monitoring active").setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text)).setContentIntent(launch(this)).setOngoing(true).setOnlyAlertOnce(true).addAction(new Notification.Action.Builder(null,"Terminate monitoring",stop).build()).build();
    }
    @Override public void onCreate(){super.onCreate();nm=getSystemService(NotificationManager.class);channels(this);}
    @Override public int onStartCommand(Intent intent,int flags,int startId){
        SharedPreferences p=getSharedPreferences(PREFS,MODE_PRIVATE);
        if(intent!=null&&STOP.equals(intent.getAction())){p.edit().putBoolean("enabled",false).remove("cursor_"+p.getString("host","")).commit();stopNow();return START_NOT_STICKY;}
        String selected=p.getString("host","");
        if(!p.getBoolean("enabled",false)||!privateIp(selected)){stopNow();return START_NOT_STICKY;}
        if(running&&selected.equals(host)&&task!=null&&!task.isCancelled())return START_STICKY;
        generation++;int g=generation;
        if(task!=null)task.cancel(true);
        HttpURLConnection previous=connection;if(previous!=null)previous.disconnect();
        boolean switched=!selected.equals(host);host=selected;status="Connecting to "+host;if(switched)nm.cancel(101);
        if(Build.VERSION.SDK_INT>=34)startForeground(NOTICE,ongoing(status),android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);else startForeground(NOTICE,ongoing(status));running=true;
        if(wake==null){wake=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ClimateHub:ContinuousMonitoring");wake.setReferenceCounted(false);wake.acquire();}
        final String h=host;
        task=worker.scheduleWithFixedDelay(()->poll(h,g),0,5,TimeUnit.SECONDS);
        return START_STICKY;
    }
    private boolean active(int g){SharedPreferences p=getSharedPreferences(PREFS,MODE_PRIVATE);return running&&generation==g&&p.getBoolean("enabled",false)&&host.equals(p.getString("host",""));}
    private String request(String h,String path,int g)throws Exception{
        if(!active(g))throw new InterruptedException();
        HttpURLConnection c=(HttpURLConnection)new URL("http://"+h+":8080/api/"+path).openConnection();connection=c;
        try{c.setConnectTimeout(4000);c.setReadTimeout(5000);c.setInstanceFollowRedirects(false);c.setUseCaches(false);c.setRequestProperty("X-Climate-Hub","web");int code=c.getResponseCode();if(code!=200)throw new IOException("HTTP "+code);
            try(InputStream in=c.getInputStream(); ByteArrayOutputStream out=new ByteArrayOutputStream()){
                byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(!active(g))throw new InterruptedException();out.write(b,0,n);if(out.size()>524288)throw new IOException("Response too large");}return new String(out.toByteArray(),StandardCharsets.UTF_8);
            }
        }finally{c.disconnect();if(connection==c)connection=null;}
    }
    private String measurement(JSONObject s){
        JSONObject d=s.optJSONObject("latest");if(d==null)return "Waiting for sender telemetry";
        JSONObject sender=s.optJSONObject("sender"),cfg=sender==null?null:sender.optJSONObject("config");if(cfg==null)cfg=s.optJSONObject("config");
        long limit=cfg==null?13000:Math.max(13000,Math.max(2*cfg.optLong("publish_ms",5000)+3000,2*cfg.optLong("sample_ms",2500)+3000));
        if("offline".equals(s.optString("senderAvailability"))||Math.max(0,System.currentTimeMillis()-d.optLong("received_at",0))>limit)return "Sender telemetry stale / offline";
        if(!d.optBoolean("reading_ok"))return "Sensor error · "+d.optString("mode","");
        return String.format(java.util.Locale.US,"%.1f °C · %.1f%% RH · %s · %s",d.optDouble("avg_temperature"),d.optDouble("avg_humidity"),d.optString("status","Unknown"),d.optString("mode",""));
    }
    private void update(String text,int g){
        new Handler(Looper.getMainLooper()).post(()->{if(active(g)){status=text;nm.notify(NOTICE,ongoing(text));}});
    }
    private void poll(String h,int g){
        if(!active(g))return;
        try{
            JSONObject s=new JSONObject(request(h,"snapshot",g));
            String reading=measurement(s);update(reading,g);
            JSONArray events=new JSONArray(request(h,"alerts",g));
            if(!active(g))return;
            SharedPreferences p=getSharedPreferences(PREFS,MODE_PRIVATE);
            String k="cursor_"+h,old=p.getString(k,null);
            if(events.length()==0)return;
            JSONObject top=events.getJSONObject(0);String newest=top.getString("id");
            if(newest.equals(old))return;
            JSONObject warning=null;
            if(old==null){
                JSONObject d=s.optJSONObject("latest");
                if(top.optBoolean("active")&&d!=null&&d.optBoolean("alert")&&top.optString("status").equals(d.optString("status"))&&!reading.startsWith("Sender telemetry stale")&&!reading.startsWith("Waiting"))warning=top;
            }else{
                for(int i=0;i<events.length();i++){JSONObject e=events.getJSONObject(i);if(old.equals(e.getString("id")))break;if(warning==null&&e.optBoolean("active"))warning=e;}
            }
            final JSONObject event=warning;
            new Handler(Looper.getMainLooper()).post(()->{
                if(!active(g))return;
                p.edit().putString(k,newest).apply();
                if(event!=null&&nm.areNotificationsEnabled()){
                    String text=String.format(java.util.Locale.US,"%s °C / %s%% RH · %s",event.isNull("temperature")?"—":event.optString("temperature"),event.isNull("humidity")?"—":event.optString("humidity"),event.optString("mode",""));
                    Notification n=new Notification.Builder(this,ALERTS).setSmallIcon(android.R.drawable.ic_dialog_alert).setContentTitle("Climate warning · "+event.optString("status")).setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text)).setWhen(event.optLong("received_at",System.currentTimeMillis())).setShowWhen(true).setContentIntent(launch(this)).setAutoCancel(true).build();
                    nm.notify(101,n);
                }
            });
        }catch(Exception e){update(e.getMessage()!=null&&e.getMessage().contains("HTTP 401")?"Authentication unavailable · enable WEB_AUTO_AUTH on PC":"Server unavailable · retrying automatically",g);}
    }
    private void stopNow(){running=false;generation++;status="Stopped";if(task!=null)task.cancel(true);HttpURLConnection c=connection;if(c!=null)c.disconnect();if(wake!=null&&wake.isHeld())wake.release();wake=null;stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}
    @Override public void onDestroy(){running=false;generation++;status="Stopped";if(task!=null)task.cancel(true);HttpURLConnection c=connection;if(c!=null)c.disconnect();worker.shutdownNow();if(wake!=null&&wake.isHeld())wake.release();wake=null;super.onDestroy();}
    @Override public IBinder onBind(Intent intent){return null;}
}
