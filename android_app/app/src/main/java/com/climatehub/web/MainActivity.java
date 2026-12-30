package com.climatehub.web;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.*;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.webkit.*;
import android.widget.*;

public class MainActivity extends Activity {
    private WebView web;
    private TextView serverLabel;
    private volatile String origin;
    private AlertDialog serverDialog;
    private boolean clearHistoryOnLoad;
    private static final String DEFAULT_HOST="192.168.68.102";
    private TextView status, monitorStatus;
    private Button monitorButton;
    private LinearLayout chromePanel;
    private Boolean styledMonitoring;
    private boolean chromeCollapsed=false, touchScrolling=false, chromeChangedThisGesture=false;
    private long gestureUntil=0, ignoreScrollUntil=0;
    private int scrollAccum=0;
    private float downX,downY;
    // CSSOM property changes work with the existing strict Nginx CSP;
    // injecting an inline <style> element would be blocked by style-src 'self'.
    private static final String CHROME_JS="(function(hidden){var h=document.querySelector('body > header');if(!h)return;"
        +"h.style.transition=window.matchMedia('(prefers-reduced-motion: reduce)').matches?'none':'transform 180ms ease, opacity 180ms ease';"
        +"h.style.transform=hidden?'translateY(-110%)':'';h.style.opacity=hidden?'0':'';"
        +"h.style.pointerEvents=hidden?'none':'';})(";
    private final Handler ui=new Handler(Looper.getMainLooper());
    private boolean visible=false, pageFailed=false, pageReady=false;
    private int retryDelay=2000;
    private final Runnable retry=()->{if(visible&&pageFailed&&origin!=null)loadPage();};
    private final Runnable monitorTick=new Runnable(){public void run(){if(visible){updateMonitoringUi();ui.postDelayed(this,1000);}}};
    private int notificationId=1000;
    private String pendingCsv;
    private static final int EXPORT=41;
    private static final String CHANNEL="climate_alerts";
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        MonitoringService.channels(this);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(Color.rgb(16,24,32));
        root.setOnApplyWindowInsetsListener((v,insets)->{if(Build.VERSION.SDK_INT>=30){android.graphics.Insets a=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());v.setPadding(a.left,a.top,a.right,a.bottom);}else{v.setPadding(0,insets.getSystemWindowInsetTop(),0,insets.getSystemWindowInsetBottom());}return insets;});
        root.setFocusableInTouchMode(true);
        chromePanel=new LinearLayout(this);chromePanel.setOrientation(LinearLayout.VERTICAL);
        chromePanel.setPadding(dp(12),dp(8),dp(12),dp(12));
        chromePanel.setBackground(gradient(0xff172832,0xff101b25,0xff29404d,0));
        root.addView(chromePanel,new LinearLayout.LayoutParams(-1,-2));
        LinearLayout bar=new LinearLayout(this);bar.setOrientation(LinearLayout.HORIZONTAL);bar.setGravity(Gravity.CENTER_VERTICAL);
        serverLabel=new TextView(this);serverLabel.setTextColor(0xffedf5f8);serverLabel.setTextSize(15);serverLabel.setTypeface(Typeface.DEFAULT,Typeface.BOLD);serverLabel.setText("Server · "+savedHost());
        bar.addView(serverLabel,new LinearLayout.LayoutParams(0,-2,1));
        Button connect=new Button(this);connect.setText("⚙  Settings");connect.setContentDescription("Server settings");connect.setAllCaps(false);connect.setTextColor(0xffb5f6e2);connect.setTextSize(13);connect.setTypeface(Typeface.DEFAULT,Typeface.BOLD);connect.setMinHeight(dp(44));connect.setMinimumHeight(dp(44));connect.setMinWidth(dp(72));connect.setPadding(dp(12),dp(8),dp(12),dp(8));connect.setStateListAnimator(null);connect.setBackgroundTintList(null);
        connect.setBackground(new RippleDrawable(ColorStateList.valueOf(0x3373e7c4),gradient(0xff24483f,0xff18372f,0xff42685b,10),null));
        LinearLayout.LayoutParams openParams=new LinearLayout.LayoutParams(-2,-2);openParams.leftMargin=dp(8);bar.addView(connect,openParams);chromePanel.addView(bar);
        status=new TextView(this);status.setTextColor(0xffa2b7c3);status.setTextSize(12);status.setPadding(dp(2),dp(4),dp(2),dp(2));status.setText("Change server in Settings");chromePanel.addView(status);
        monitorStatus=new TextView(this);monitorStatus.setTextColor(Color.rgb(114,227,194));monitorStatus.setTextSize(13);monitorStatus.setPadding(dp(2),dp(2),dp(2),dp(8));chromePanel.addView(monitorStatus);
        monitorButton=new Button(this);monitorButton.setAllCaps(false);monitorButton.setTextSize(14);monitorButton.setTypeface(Typeface.DEFAULT,Typeface.BOLD);monitorButton.setTextColor(Color.WHITE);monitorButton.setGravity(Gravity.CENTER);monitorButton.setMinHeight(dp(54));monitorButton.setMinimumHeight(dp(54));monitorButton.setPadding(dp(12),dp(10),dp(12),dp(12));monitorButton.setStateListAnimator(null);monitorButton.setBackgroundTintList(null);
        chromePanel.addView(monitorButton,new LinearLayout.LayoutParams(-1,-2));
        monitorButton.setOnClickListener(v->toggleMonitoring());
        web=new WebView(this);root.addView(web,new LinearLayout.LayoutParams(-1,0,1));setContentView(root);root.requestFocus();
        web.setOnTouchListener((v,event)->{trackChromeGesture(event);return false;});
        web.setOnScrollChangeListener((v,x,y,oldX,oldY)->onWebScroll(y,oldY));
        WebSettings settings=web.getSettings();settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);settings.setCacheMode(WebSettings.LOAD_NO_CACHE);settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);settings.setJavaScriptCanOpenWindowsAutomatically(false);settings.setSupportMultipleWindows(false);
        web.addJavascriptInterface(new Bridge(),"ClimateAndroid");
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return !allowed(r.getUrl());}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){if(!allowed(r.getUrl()))return new WebResourceResponse("text/plain","UTF-8",new java.io.ByteArrayInputStream(new byte[0]));return null;}
            @Override public void onPageFinished(WebView v,String url){if(allowed(Uri.parse(url))&&!pageFailed){pageReady=true;retryDelay=2000;status.setText("Local website • auto refresh enabled");ui.removeCallbacks(retry);if(clearHistoryOnLoad){v.clearHistory();clearHistoryOnLoad=false;}installServerSettings();applyWebChrome();}}
            @Override public void onReceivedError(WebView v,WebResourceRequest r,WebResourceError e){if(r.isForMainFrame()&&allowed(r.getUrl()))failed("Connection unavailable");}
            @Override public void onReceivedHttpError(WebView v,WebResourceRequest r,WebResourceResponse e){if(r.isForMainFrame()&&allowed(r.getUrl()))failed("Website HTTP "+e.getStatusCode());}
            @Override public boolean onRenderProcessGone(WebView v,RenderProcessGoneDetail detail){v.removeJavascriptInterface("ClimateAndroid");if(v.getParent() instanceof android.view.ViewGroup)((android.view.ViewGroup)v.getParent()).removeView(v);v.destroy();web=null;recreate();return true;}
        });
        connect.setOnClickListener(v->showServerSettings());selectHost(savedHost(),false);
    }
    private int dp(float value){return Math.round(value*getResources().getDisplayMetrics().density);}
    private GradientDrawable gradient(int top,int bottom,int stroke,int radius){
        GradientDrawable g=new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,new int[]{top,bottom});
        g.setCornerRadius(dp(radius));if(stroke!=0)g.setStroke(dp(1),stroke);return g;
    }
    private Drawable buttonLayer(boolean on,boolean pressed){
        int base=on?0xff681d2b:0xff124b3d;
        int top=on?(pressed?0xffc93449:0xffff6872):(pressed?0xff227b64:0xff4cbf9e);
        int bottom=on?(pressed?0xff9d213a:0xffcd2947):(pressed?0xff145c49:0xff217e65);
        int edge=on?0xfffc8992:0xff75e1c4;
        LayerDrawable layers=new LayerDrawable(new Drawable[]{gradient(base,base,0,14),gradient(top,bottom,edge,14)});
        layers.setLayerInset(1,0,pressed?dp(3):0,0,pressed?dp(1):dp(4));
        return layers;
    }
    private void styleMonitoringButton(boolean on){
        if(styledMonitoring!=null&&styledMonitoring==on)return;
        styledMonitoring=on;
        StateListDrawable states=new StateListDrawable();
        states.addState(new int[]{android.R.attr.state_pressed},buttonLayer(on,true));
        states.addState(new int[]{},buttonLayer(on,false));
        monitorButton.setBackground(new RippleDrawable(ColorStateList.valueOf(0x38ffffff),states,gradient(Color.WHITE,Color.WHITE,0,14)));
        monitorButton.setTextColor(Color.WHITE);
        monitorButton.setPadding(dp(12),dp(10),dp(12),dp(12));
    }
    private void trackChromeGesture(android.view.MotionEvent e){
        switch(e.getActionMasked()){
            case MotionEvent.ACTION_DOWN:
                downX=e.getRawX();downY=e.getRawY();touchScrolling=false;chromeChangedThisGesture=false;scrollAccum=0;gestureUntil=0;break;
            case MotionEvent.ACTION_MOVE:
                float dx=e.getRawX()-downX,dy=e.getRawY()-downY;
                if(Math.abs(dy)>dp(12)&&Math.abs(dy)>Math.abs(dx)*1.25f){
                    touchScrolling=true;gestureUntil=SystemClock.uptimeMillis()+350;
                    if(chromeCollapsed&&!chromeChangedThisGesture&&dy>dp(28)&&web.getScrollY()<=dp(8)){
                        chromeChangedThisGesture=true;web.post(()->setChromeCollapsed(false));
                    }
                }break;
            case MotionEvent.ACTION_UP:
                if(touchScrolling)gestureUntil=SystemClock.uptimeMillis()+350;
                touchScrolling=false;break;
            case MotionEvent.ACTION_CANCEL:
                touchScrolling=false;gestureUntil=0;break;
            default:break;
        }
    }
    private void onWebScroll(int y,int oldY){
        if(!pageReady||SystemClock.uptimeMillis()<ignoreScrollUntil||chromeChangedThisGesture)return;
        if(!touchScrolling&&SystemClock.uptimeMillis()>gestureUntil){
            if(chromeCollapsed&&y==0&&oldY>0)setChromeCollapsed(false);
            return;
        }
        int delta=y-oldY;if(delta==0)return;
        if((scrollAccum>0&&delta<0)||(scrollAccum<0&&delta>0))scrollAccum=0;
        scrollAccum+=delta;
        if(!chromeCollapsed&&scrollAccum>=dp(28)&&y>=dp(40)){
            chromeChangedThisGesture=true;web.post(()->setChromeCollapsed(true));
        }else if(chromeCollapsed&&(scrollAccum<=-dp(24)||(delta<0&&y<=dp(8)))){
            chromeChangedThisGesture=true;web.post(()->setChromeCollapsed(false));
        }
    }
    private void setChromeCollapsed(boolean collapse){
        if(chromePanel==null||chromeCollapsed==collapse)return;
        if(collapse&&(!visible||!pageReady||pageFailed))return;
        chromeCollapsed=collapse;scrollAccum=0;ignoreScrollUntil=SystemClock.uptimeMillis()+250;
        chromePanel.animate().cancel();
        if(collapse){chromePanel.setVisibility(View.GONE);chromePanel.setAlpha(1f);}
        else{chromePanel.setAlpha(0f);chromePanel.setVisibility(View.VISIBLE);chromePanel.animate().alpha(1f).setDuration(150).start();}
        applyWebChrome();
    }
    private void applyWebChrome(){
        if(!pageReady||!currentPageAllowed())return;
        web.evaluateJavascript(CHROME_JS+chromeCollapsed+");",null);
    }
    private SharedPreferences monitoring(){return getSharedPreferences(MonitoringService.PREFS,MODE_PRIVATE);}
    private boolean enabled(){return monitoring().getBoolean("enabled",true);}
    private void updateMonitoringUi(){
        if(monitorButton==null)return;
        boolean on=enabled();styleMonitoringButton(on);String label=on?"■  Terminate continuous monitoring":"▶  Start continuous monitoring";if(!label.contentEquals(monitorButton.getText()))monitorButton.setText(label);
        String text=on?(MonitoringService.running?MonitoringService.status:"Starting / waiting for monitoring service") : "Background monitoring stopped · open dashboard stays live";
        if(on&&!getSystemService(NotificationManager.class).areNotificationsEnabled())text+=" · notifications disabled";
        if(!text.contentEquals(monitorStatus.getText()))monitorStatus.setText(text);
    }
    private void startMonitoring(String host){
        SharedPreferences p=monitoring();String oldHost=p.getString("host","");
        SharedPreferences.Editor edit=p.edit().putString("host",host).putBoolean("enabled",true);
        if(!host.equals(oldHost))edit.remove("cursor_"+host);edit.apply();
        try{startForegroundService(new Intent(this,MonitoringService.class));}catch(Exception ex){p.edit().putBoolean("enabled",false).apply();Toast.makeText(this,"Could not start monitoring: "+ex.getMessage(),Toast.LENGTH_LONG).show();}
        if(Build.VERSION.SDK_INT>=33&&!p.getBoolean("permissionAsked",false)&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){p.edit().putBoolean("permissionAsked",true).apply();requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},42);}
        updateMonitoringUi();
    }
    private void toggleMonitoring(){
        if(enabled()){
            SharedPreferences p=monitoring();p.edit().putBoolean("enabled",false).remove("cursor_"+p.getString("host","")).commit();
            stopService(new Intent(this,MonitoringService.class));updateMonitoringUi();
        }else{
            String host=savedHost();if(!privateIp(host)){showServerSettings();return;}
            monitoring().edit().remove("cursor_"+host).apply();startMonitoring(host);
            if(origin==null||!origin.equals("http://"+host+":8080"))selectHost(host,false);
        }
    }
    private void failed(String reason){pageFailed=true;pageReady=false;setChromeCollapsed(false);status.setText(reason+" · retrying automatically");scheduleRetry();}
    private void scheduleRetry(){ui.removeCallbacks(retry);if(visible){ui.postDelayed(retry,retryDelay);retryDelay=Math.min(30000,retryDelay*2);}}
    private void loadPage(){if(web==null||origin==null)return;setChromeCollapsed(false);ui.removeCallbacks(retry);pageFailed=false;pageReady=false;status.setText("Opening "+origin);web.loadUrl(origin+"/");}
    @Override protected void onResume(){super.onResume();visible=true;String host=savedHost();if(enabled()&&(!MonitoringService.running||!host.equals(monitoring().getString("host","")))&&privateIp(host))startMonitoring(host);if(web!=null){web.onResume();if(web.getScrollY()==0)setChromeCollapsed(false);if(pageFailed){retryDelay=2000;loadPage();}else if(pageReady&&currentPageAllowed())web.evaluateJavascript("if(typeof poll==='function')poll();if(typeof refreshAlerts==='function')refreshAlerts();if(typeof refreshReport==='function'&&!document.getElementById('history').hidden&&hasAuth())refreshReport(true);",null);}ui.removeCallbacks(monitorTick);ui.post(monitorTick);}
    @Override protected void onPause(){visible=false;ui.removeCallbacks(retry);ui.removeCallbacks(monitorTick);if(web!=null)web.onPause();super.onPause();}
    private boolean allowed(Uri uri){return origin!=null&&"http".equals(uri.getScheme())&&origin.equals("http://"+uri.getHost()+":"+uri.getPort())&&uri.getUserInfo()==null;}
    private boolean privateIp(String s){return MonitoringService.privateIp(s);}
    private String savedHost(){String h=getPreferences(MODE_PRIVATE).getString("ip",DEFAULT_HOST);return privateIp(h)?h:DEFAULT_HOST;}
    private void showServerSettings(){
        if(isFinishing()||isDestroyed()||(serverDialog!=null&&serverDialog.isShowing()))return;
        LinearLayout body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);body.setPadding(dp(24),dp(8),dp(24),dp(4));
        TextView help=new TextView(this);help.setTextColor(0xffa2b7c3);help.setTextSize(14);help.setText("Enter the private IPv4 address of the PC hosting Climate Hub. Port 8080 is automatic. Switching servers reloads the dashboard and discards unsaved edits; monitoring keeps its current ON/OFF preference.");body.addView(help);
        EditText field=new EditText(this);field.setSingleLine(true);field.setTextSize(18);field.setTextColor(0xffedf5f8);field.setHint("192.168.1.100");field.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_URI);field.setText(savedHost());field.setSelectAllOnFocus(true);field.setBackgroundTintList(ColorStateList.valueOf(0xff72e3c2));
        LinearLayout.LayoutParams fp=new LinearLayout.LayoutParams(-1,-2);fp.topMargin=dp(14);body.addView(field,fp);
        TextView note=new TextView(this);note.setTextColor(0xff9bb2bf);note.setTextSize(12);note.setText("Saved on this phone • no APK rebuild needed");body.addView(note);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Server settings").setView(body).setNegativeButton("Cancel",null).setPositiveButton("Save & connect",null).create();
        serverDialog=dialog;dialog.setOnDismissListener(d->{if(serverDialog==dialog)serverDialog=null;});
        dialog.setOnShowListener(d->{dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{String host=field.getText().toString().trim();if(!privateIp(host)){field.setError("Enter a private IPv4 address, without http:// or port");return;}dialog.dismiss();selectHost(host,true);});});
        dialog.show();if(dialog.getWindow()!=null)dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);field.requestFocus();
    }
    private void selectHost(String host,boolean userAction){
        if(!privateIp(host)){status.setText("Invalid server address. Open Settings.");return;}
        String next="http://"+host+":8080";boolean changed=!next.equals(origin);
        getPreferences(MODE_PRIVATE).edit().putString("ip",host).apply();serverLabel.setText("Server · "+host);
        if(changed){
            pageReady=false;origin=next;clearHistoryOnLoad=true;web.stopLoading();
            if(enabled()&&visible)startMonitoring(host);
            else if(!enabled()){
                SharedPreferences p=monitoring();String old=p.getString("host","");
                SharedPreferences.Editor e=p.edit().putString("host",host);if(!host.equals(old))e.remove("cursor_"+host);e.apply();
            }
            retryDelay=2000;loadPage();
        }else if(userAction&&(!pageReady||pageFailed)){retryDelay=2000;loadPage();}
        updateMonitoringUi();
    }
    private static final String SETTINGS_JS="(function(){var s=document.getElementById('settings');if(!s||document.getElementById('android-server-settings'))return;"
        +"var a=document.createElement('article');a.id='android-server-settings';var h=document.createElement('h2');h.textContent='Android server address';a.appendChild(h);"
        +"var p=document.createElement('p');p.className='muted';p.textContent='Change the IP for this app and its continuous monitoring service.';a.appendChild(p);"
        +"var b=document.createElement('button');b.type='button';b.className='primary';b.textContent='Change server IP';b.addEventListener('click',function(){ClimateAndroid.openServerSettings();});a.appendChild(b);"
        +"var head=s.querySelector('.heading');if(head)head.after(a);else s.prepend(a);})();";
    private void installServerSettings(){if(pageReady&&currentPageAllowed())web.evaluateJavascript(SETTINGS_JS,null);}
    private boolean currentPageAllowed(){return web!=null&&web.getUrl()!=null&&allowed(Uri.parse(web.getUrl()));}
    private class Bridge {
        @JavascriptInterface public void openServerSettings(){runOnUiThread(()->{if(visible&&pageReady&&currentPageAllowed())showServerSettings();});}
        @JavascriptInterface public void requestNotifications(){runOnUiThread(()->{if(currentPageAllowed()&&Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},42);});}
        @JavascriptInterface public void notify(String title,String message){runOnUiThread(()->{if(!currentPageAllowed()||!getSystemService(NotificationManager.class).areNotificationsEnabled())return;if(enabled()&&MonitoringService.running&&!"Climate Hub test".equals(title))return;if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)return;Intent launch=new Intent(MainActivity.this,MainActivity.class);PendingIntent pi=PendingIntent.getActivity(MainActivity.this,0,launch,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);Notification n=new Notification.Builder(MainActivity.this,CHANNEL).setSmallIcon(android.R.drawable.ic_dialog_alert).setContentTitle(title.substring(0,Math.min(80,title.length()))).setContentText(message.substring(0,Math.min(200,message.length()))).setContentIntent(pi).setAutoCancel(true).build();getSystemService(NotificationManager.class).notify(notificationId++,n);});}
        @JavascriptInterface public void shareCsv(String text){runOnUiThread(()->{if(!currentPageAllowed()||text.length()>1000000||pendingCsv!=null)return;pendingCsv=text;Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/csv").putExtra(Intent.EXTRA_TITLE,"climate-report.csv");try{startActivityForResult(i,EXPORT);}catch(Exception e){pendingCsv=null;Toast.makeText(MainActivity.this,"No file picker available",Toast.LENGTH_SHORT).show();}});}
    }
    @Override protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);if(request==EXPORT){String csv=pendingCsv;pendingCsv=null;if(result==RESULT_OK&&data!=null&&csv!=null){try(java.io.OutputStream out=getContentResolver().openOutputStream(data.getData())){if(out==null)throw new java.io.IOException();out.write(csv.getBytes(java.nio.charset.StandardCharsets.UTF_8));Toast.makeText(this,"Report saved",Toast.LENGTH_SHORT).show();}catch(Exception e){Toast.makeText(this,"Could not save report",Toast.LENGTH_LONG).show();}}}}
    @Override public void onBackPressed(){if(web!=null&&pageReady&&web.canGoBack()){WebBackForwardList list=web.copyBackForwardList();int index=list.getCurrentIndex()-1;if(index>=0&&allowed(Uri.parse(list.getItemAtIndex(index).getUrl()))){web.goBack();return;}}super.onBackPressed();}
    @Override protected void onDestroy(){ui.removeCallbacksAndMessages(null);if(serverDialog!=null)serverDialog.dismiss();if(web!=null){web.removeJavascriptInterface("ClimateAndroid");web.destroy();}super.onDestroy();}
}
