package il.co.omers.pdf;
import android.app.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.content.*;
import android.net.Uri;
import android.provider.*;
import android.text.*;
import android.database.Cursor;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader;
import com.tom_roush.pdfbox.pdmodel.*;
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle;
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException;
import com.tom_roush.pdfbox.multipdf.PDFMergerUtility;

public final class Main extends Activity {
    boolean he,night,dirty,full;
    volatile boolean busy;
    int bg,fg,soft,panel,accent,index,total;
    static final int NAVY=0xff112543,BLUE=0xff1263d4,WHITE=Color.WHITE;
    SharedPreferences pref;
    FrameLayout root;
    LinearLayout body,nav,bottom,top;
    TextView counter,title;
    PageView view;
    ProgressBar progress;
    File current,folder;
    String name,password="";
    ArrayDeque<File> undo=new ArrayDeque<>(),redo=new ArrayDeque<>();
    ExecutorService worker=Executors.newSingleThreadExecutor();
    Uri camera,source;
    File outgoing;String outType;
    boolean saveDocument;
    interface Work<T>{T call()throws Exception;}
    interface Done<T>{void ok(T result);}
    interface Mutation{void change(PDDocument doc)throws Exception;}
    String s(String h,String e){return he?h:e;}
    int dp(float n){return Math.round(n*getResources().getDisplayMetrics().density);}
    void toast(String t){Toast.makeText(this,t,Toast.LENGTH_LONG).show();}
    void error(Throwable e){
        android.util.Log.e("PDFEditorHE","Operation failed: "+e.getClass().getSimpleName());
        toast(s("הפעולה לא הושלמה. ","Operation failed. ")+(e instanceof IllegalArgumentException||e.getClass()==IOException.class?String.valueOf(e.getMessage()):s("בדוק את הקובץ ואת הרשאות הגישה.","Check the file and access permissions.")));
    }
    <T> void job(Work<T> fn,Done<T> done){job(fn,done,this::error);}
    <T> void job(Work<T> fn,Done<T> done,Done<Throwable> fail){
        if(busy){toast(s("נא להמתין לסיום הפעולה","Please wait for this task"));return;}
        busy=true;progress.setVisibility(View.VISIBLE);
        worker.execute(()->{
            try{T result=fn.call();runOnUiThread(()->{if(!finishJob())return;try{done.ok(result);}catch(Exception ex){error(ex);}});}
            catch(Exception|OutOfMemoryError ex){runOnUiThread(()->{if(finishJob())fail.ok(ex);});}
        });
    }
    boolean finishJob(){busy=false;progress.setVisibility(View.GONE);return !isFinishing()&&!isDestroyed();}
    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        PDFBoxResourceLoader.init(getApplicationContext());
        pref=getSharedPreferences("reader",MODE_PRIVATE);he=pref.getBoolean("he",true);night=pref.getBoolean("night",false);
        folder=new File(getCacheDir(),"job-"+UUID.randomUUID());folder.mkdirs();
        for(File dir:new File[]{getCacheDir(),new File(getCacheDir(),"exchange")}){
            File[] fs=dir.listFiles();if(fs!=null)for(File f:fs)if((dir.getName().equals("exchange")||f.getName().startsWith("job-"))&&System.currentTimeMillis()-f.lastModified()>86400000L)clean(f);
        }
        root=new FrameLayout(this);root.setBackgroundColor(NAVY);setContentView(root);
        root.setOnApplyWindowInsetsListener((v,in)->{v.setPadding(in.getSystemWindowInsetLeft(),in.getSystemWindowInsetTop(),in.getSystemWindowInsetRight(),in.getSystemWindowInsetBottom());return in;});
        body=col();root.addView(body,new FrameLayout.LayoutParams(-1,-1));
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);progress.setIndeterminate(true);
        progress.setVisibility(View.GONE);root.addView(progress,new FrameLayout.LayoutParams(-1,dp(5),Gravity.TOP));
        home();
        Intent intent=getIntent();
        Uri u=Intent.ACTION_SEND.equals(intent.getAction())?intent.getParcelableExtra(Intent.EXTRA_STREAM):intent.getData();
        if(state!=null){
            File file=new File(state.getString("current",""));
            if(state.containsKey("camera"))camera=Uri.parse(state.getString("camera"));
            if(state.containsKey("out"))outgoing=new File(state.getString("out"));
            saveDocument=state.getBoolean("saveDocument");if(state.containsKey("src"))source=Uri.parse(state.getString("src"));
            if(file.isFile()&&file.getParentFile().getParentFile().equals(getCacheDir())){
                name=state.getString("name");index=state.getInt("index");current=file;folder=file.getParentFile();
                dirty=state.getBoolean("dirty");total=state.getInt("total");
                if(state.getBoolean("locked"))prompt(s("הגדר סיסמה מחדש לשמירת העותק","Set an export password again"),"",true,v->{if(v.isEmpty()){home();return;}password=v;editor();});
                else editor();
            }
        }else if(u!=null&&"content".equals(u.getScheme())&&!"il.co.omers.pdf.files".equals(u.getAuthority())){
            if(intent.getType()!=null&&intent.getType().startsWith("image/"))photo(u,IMAGE);
            else open(u);
        }
    }
    static void clean(File f){File[] kids=f.listFiles();if(kids!=null)for(File child:kids)if(child.isFile())child.delete();f.delete();}
    protected void onSaveInstanceState(Bundle b){
        super.onSaveInstanceState(b);
        if(current!=null){b.putString("current",current.getPath());b.putString("name",name);b.putBoolean("dirty",dirty);
            b.putInt("total",total);b.putInt("index",index);b.putBoolean("locked",!password.isEmpty());}
        if(camera!=null)b.putString("camera",camera.toString());if(outgoing!=null)b.putString("out",outgoing.getPath());
        b.putBoolean("saveDocument",saveDocument);if(source!=null)b.putString("src",source.toString());
    }
    protected void onDestroy(){super.onDestroy();if(isFinishing())worker.execute(()->clean(folder));worker.shutdown();}
    LinearLayout col(){LinearLayout v=new LinearLayout(this);v.setOrientation(LinearLayout.VERTICAL);return v;}
    LinearLayout row(){LinearLayout v=new LinearLayout(this);v.setGravity(Gravity.CENTER_VERTICAL);return v;}
    void add(LinearLayout p,View v,int w,int h,float weight){
        p.addView(v,new LinearLayout.LayoutParams(w<1?w:dp(w),h<1?h:dp(h),weight));
    }
    void gap(LinearLayout c,int h){add(c,new Space(this),-1,h,0);}
    GradientDrawable round(int color,int radius){GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));return d;}
    TextView text(String t,int size,int color,boolean bold){
        TextView v=new TextView(this);v.setText(t);v.setTextSize(size);v.setTextColor(color);
        if(bold)v.setTypeface(Typeface.create("sans-serif-medium",0));v.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
        v.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);v.setPadding(dp(8),dp(4),dp(8),dp(4));return v;
    }
    TextView btn(String label,int color,int ink,Runnable action){
        TextView t=text(label,15,ink,true);t.setGravity(Gravity.CENTER);t.setMinHeight(dp(47));
        t.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x3374a4e8),round(color,13),null));
        t.setOnClickListener(v->{if(!busy)action.run();});t.setFocusable(true);return t;
    }
    TextView btn(String label,Runnable a){return btn(label,panel,accent,a);}
    void line(LinearLayout l,String label,Runnable f){TextView t=btn(label,f);t.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);add(l,t,-1,-2,0);gap(l,4);}
    void pair(LinearLayout p,String a,Runnable fa,String b,Runnable fb){
        LinearLayout l=row();add(l,btn(a,fa),0,-2,1);add(l,new Space(this),8,1,0);add(l,btn(b,fb),0,-2,1);p.addView(l);gap(p,8);
    }
    void palette(){
        root.setLayoutDirection(he?View.LAYOUT_DIRECTION_RTL:View.LAYOUT_DIRECTION_LTR);
        bg=night?0xff101d2f:0xfff1f5fb;panel=night?0xff1c304a:WHITE;fg=night?WHITE:NAVY;
        soft=night?0xffbdcee3:0xff4c607a;accent=night?0xff94c5ff:0xff1058bb;body.setBackgroundColor(bg);
    }
    AlertDialog.Builder dialog(String header){
        AlertDialog.Builder b=new AlertDialog.Builder(this,night?android.R.style.Theme_Material_Dialog_Alert:android.R.style.Theme_Material_Light_Dialog_Alert);
        if(header!=null)b.setTitle(header);return b;
    }
    AlertDialog show(AlertDialog.Builder b){
        AlertDialog d=b.create();d.getWindow().getDecorView().setLayoutDirection(root.getLayoutDirection());d.show();return d;
    }
    void list(String label,String[] opts,Done<Integer> action){show(dialog(label).setItems(opts,(d,i)->action.ok(i)).setNegativeButton(s("ביטול","Cancel"),null));}
    void confirm(String msg,Runnable action){show(dialog(null).setMessage(msg).setPositiveButton(s("אישור","OK"),(d,i)->action.run()).setNegativeButton(s("ביטול","Cancel"),null));}
    EditText input(String hint,String value){
        EditText e=new EditText(this);e.setTextColor(fg);e.setHintTextColor(soft);e.setHint(hint);e.setText(value);e.setTextSize(16);e.setSelectAllOnFocus(true);e.setMaxLines(6);return e;
    }
    ScrollView scroll(View content){ScrollView v=new ScrollView(this);v.addView(content);return v;}
    LinearLayout sheet(){LinearLayout l=col();l.setPadding(dp(16),dp(8),dp(16),dp(12));l.setBackgroundColor(bg);return l;}
    void prompt(String label,String value,boolean secret,Done<String> f){
        EditText e=input(label,value);if(secret){e.setInputType(129);e.setSaveEnabled(false);}
        LinearLayout l=sheet();l.addView(e);
        show(dialog(label).setView(l).setPositiveButton(s("אישור","OK"),(d,i)->f.ok(e.getText().toString())).setNegativeButton(s("ביטול","Cancel"),null));
    }
    void home(){
        current=null;source=null;index=total=0;dirty=full=false;password="";undo.clear();redo.clear();view=null;body.removeAllViews();palette();
        LinearLayout h=row();h.setBackgroundColor(NAVY);h.setPadding(dp(8),0,dp(8),0);
        ImageView icon=new ImageView(this);icon.setImageDrawable(getApplicationInfo().loadIcon(getPackageManager()));
        add(h,icon,36,36,0);add(h,text("PDFEditorHE",21,WHITE,true),0,-1,1);
        add(h,btn(he?"EN":"עברית",NAVY,WHITE,()->{he=!he;pref.edit().putBoolean("he",he).apply();home();}),64,48,0);
        add(h,btn("⋮",NAVY,WHITE,this::settings),44,48,0);add(body,h,-1,60,0);
        LinearLayout main=sheet();add(body,scroll(main),-1,0,1);gap(main,15);
        LinearLayout hero=col();hero.setPadding(dp(12),dp(12),dp(12),dp(12));hero.setBackground(round(night?0xff193b69:0xffdceaff,20));
        hero.addView(text(s("המסמכים שלי","My documents"),26,fg,true));
        hero.addView(text(s("עריכה, חתימה והדפסה מהמכשיר","Edit, sign and print on your device"),15,soft,false));
        gap(hero,16);add(hero,btn(s("פתיחת מסמך PDF","Open PDF"),BLUE,WHITE,()->pick(OPEN)),-1,54,0);
        main.addView(hero);gap(main,16);
        pair(main,s("＋   מסמך ריק","＋   Blank PDF"),this::blank,s("תמונה ל־PDF","Photo to PDF"),()->pick(IMAGE));
        pair(main,s("סריקה במצלמה","Use camera"),this::capture,s("קוד QR","QR code"),this::qr);
        gap(main,8);main.addView(text(s("ספריית מסמכים","Document library"),19,fg,true));
        ArrayList<Map.Entry<String,?>> files=new ArrayList<>(getSharedPreferences("recent",0).getAll().entrySet());
        files.sort((a,b)->b.getValue().toString().compareTo(a.getValue().toString()));
        if(files.isEmpty()){TextView msg=text(s("קבצים שתפתח יופיעו כאן לגישה מהירה.","Open a document to see it here."),15,soft,false);main.addView(msg);}
        else{
            EditText query=input(s("חיפוש לפי שם","Filter names"),"");main.addView(query);LinearLayout cards=col();main.addView(cards);
            for(Map.Entry<String,?> entry:files){
                Uri uri=Uri.parse(entry.getKey());String title=entry.getValue().toString().substring(14);
                TextView t=btn(title,()->open(uri));t.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);t.setMaxLines(2);t.setEllipsize(TextUtils.TruncateAt.END);
                t.setOnLongClickListener(v->{confirm(s("להסיר מהרשימה?","Remove from list?"),()->{forget(uri);home();});return true;});
                add(cards,t,-1,58,0);
            }
            query.addTextChangedListener(new android.text.TextWatcher(){
                public void beforeTextChanged(CharSequence s,int a,int b,int c){}public void afterTextChanged(Editable e){}
                public void onTextChanged(CharSequence s,int a,int b,int c){for(int n=0;n<cards.getChildCount();n++){TextView v=(TextView)cards.getChildAt(n);v.setVisibility(v.getText().toString().toLowerCase().contains(s.toString().toLowerCase())?0:8);}}
            });
        }
    }
    void forget(Uri uri){
        getSharedPreferences("recent",0).edit().remove(uri.toString()).apply();
        try{getContentResolver().releasePersistableUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION);}catch(Exception ignored){}
    }
    void remember(Uri uri,String label){
        try{
            getContentResolver().takePersistableUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION);
            SharedPreferences recent=getSharedPreferences("recent",0);
            recent.edit().putString(uri.toString(),System.currentTimeMillis()+" "+label).apply();
            if(recent.getAll().size()>50)forget(Uri.parse(Collections.min(recent.getAll().entrySet(),(a,b)->a.getValue().toString().compareTo(b.getValue().toString())).getKey()));
        }catch(Exception ignored){}
    }
    void settings(){
        list("PDFEditorHE  ·  1.0 β",new String[]{s("מצב כהה / בהיר","Light / dark theme"),s("מחיקת רשימת המסמכים האחרונים","Clear recent files"),s("גרסאות ועדכונים ב־GitHub","Versions on GitHub"),s("תרומה ב־PayPal","Donate via PayPal"),s("אודות ופרטיות","About and privacy")},i->{
            if(i==0){night=!night;pref.edit().putBoolean("night",night).apply();home();}
            if(i==1)confirm(s("לנקות את הרשימה? הקבצים יישארו במכשיר.","Clear history? Files will be kept."),()->{for(String k:getSharedPreferences("recent",0).getAll().keySet())forget(Uri.parse(k));home();});
            if(i==2)browser("https://github.com/OmerSulymany/PDFEditorHE/releases");
            if(i==3)browser("https://paypal.me/Omerq1770");
            if(i==4)show(dialog("PDFEditorHE").setMessage(s("הקבצים מעובדים במכשיר. שמירה בספק ענן, הדפסה ושיתוף מעבירים את הקובץ ליעד שבחרת. חתימות הן תמונות הניתנות להעתקה. תבניות נשמרות בהצפנה במכשיר ונמחקות בהסרת היישום.","Files are processed locally. Saving to cloud providers, printing or sharing sends a copy to your selected service. Visual signatures can be copied. Saved templates are encrypted locally and removed on uninstall.")+"\n\nAGPL-3.0-only · PDFBox Android, ZXing (Apache 2.0), Bouncy Castle (MIT)").setPositiveButton(s("קוד המקור","Source"),(d,j)->browser("https://github.com/OmerSulymany/PDFEditorHE/tree/main/android")).setNegativeButton(s("סגור","Close"),null));
        });
    }
    void browser(String url){
        if(url==null)return;
        Uri u=Uri.parse(url).normalizeScheme();
        if(!Arrays.asList("http","https","mailto").contains(u.getScheme())||url.contains("\n")||url.contains("\r")){toast(s("קישור לא נתמך","Unsupported link"));return;}
        confirm(s("לפתוח ביישום חיצוני?","Open externally?")+"\n"+u.toString(),()->launch(new Intent("mailto".equals(u.getScheme())?Intent.ACTION_SENDTO:Intent.ACTION_VIEW,u),0));
    }
    void follow(Kit.Hit hit){if(hit.url!=null)browser(hit.url);else if(hit.page>=0)go(hit.page);}
    void editor(){
        palette();body.removeAllViews();top=row();top.setBackgroundColor(NAVY);add(body,top,-1,56,0);
        add(top,btn(he?"→":"←",NAVY,WHITE,this::leave),46,-1,0);
        title=text(name,16,WHITE,true);title.setSingleLine(true);title.setEllipsize(TextUtils.TruncateAt.MIDDLE);add(top,title,0,-1,1);
        add(top,btn(s("שמירה","Save"),NAVY,0xff98d9ff,this::save),73,-1,0);
        add(top,btn("⋮",NAVY,WHITE,this::menu),43,-1,0);
        view=new PageView(this);view.setBackgroundColor(night?0xff091422:0xffd9e2ef);
        add(body,view,-1,0,1);
        nav=row();nav.setBackgroundColor(panel);add(body,nav,-1,47,0);
        add(nav,btn(he?"›":"‹",()->go(index-1)),44,-1,0);
        counter=btn("",()->prompt(s("עבור לעמוד","Go to page"),""+(index+1),false,v->{try{go(Integer.parseInt(v)-1);}catch(Exception ignored){}}));
        counter.setTextDirection(View.TEXT_DIRECTION_LTR);add(nav,counter,0,-1,1);
        add(nav,btn(he?"‹":"›",()->go(index+1)),44,-1,0);
        add(nav,btn("−",()->view.scale(.72f,view.getWidth()/2f,view.getHeight()/2f)),42,-1,0);
        add(nav,btn("＋",()->view.scale(1.4f,view.getWidth()/2f,view.getHeight()/2f)),42,-1,0);
        add(nav,btn(s("חיפוש","Find"),this::search),72,-1,0);
        bottom=row();bottom.setBackgroundColor(NAVY);add(body,bottom,-1,56,0);
        toolsBar();go(index);
    }
    void action(String t,Runnable a){TextView b=btn(t,NAVY,WHITE,a);b.setTextSize(14);add(bottom,b,0,-1,1);}
    void toolsBar(){
        view.clear();bottom.removeAllViews();
        action(s("עריכה","Edit"),this::editMenu);action(s("חתימה","Sign"),this::signMenu);
        action(s("עמודים","Pages"),this::pages);action(s("הדפסה","Print"),()->new Print(this).show());
        action(s("כלים","Tools"),()->new Tools(this).menu());
    }
    void menu(){
        if(view.stamp!=null){toast(s("סיים את ההצבה תחילה","Finish placement first"));return;}
        list(name,new String[]{s("ביטול פעולה","Undo"),s("ביצוע חוזר","Redo"),s("שיתוף PDF","Share PDF"),s("סימניות ותוכן עניינים","Bookmarks and contents"),s("נעילה בסיסמה","Password protection"),s("מסך מלא","Full screen"),s("היפוך צבעי העמוד","Invert display"),s("התאם עמוד","Fit page"),s("סגור מסמך","Close PDF"),s("התאמה לרוחב","Fit width"),s("הערות בעמוד","Page notes")},i->{
            switch(i){
                case 0:history(undo,redo);break;case 1:history(redo,undo);break;
                case 2:savePdf(true);break;case 3:bookmarks();break;
                case 4:prompt(s("סיסמה לעותק • ריק להסרת נעילה","Password for copy • blank to unlock"),"",true,v->{password=v;dirty=true;updateTitle();toast(s("השינוי יחול בשמירת עותק","Applies when saving a copy"));});break;
                case 5:fullscreen(true);break;case 6:view.dark=!view.dark;view.invalidate();break;
                case 7:view.fit();break;case 8:leave();break;
                case 9:view.fit();if(view.image!=null)view.zoom=Math.max(1f,(view.getWidth()-dp(16))*view.ptHeight/((view.getHeight()-dp(16))*view.ptWidth));break;
                case 10:notes();
            }
        });
    }
    void fullscreen(boolean yes){full=yes;for(View v:new View[]{top,nav,bottom})v.setVisibility(yes?8:0);view.fit();}
    void updateTitle(){title.setText((dirty?"• ":"")+name);counter.setText((index+1)+" / "+total);}
    static class Frame {
        Bitmap bmp;List<RectF> notes=new ArrayList<>();List<Kit.Hit> links=new ArrayList<>();float w,h;
    }
    void go(int n){
        if(n<0||n>=total||busy)return;
        if(view.stamp!=null){toast(s("אשר או בטל את ההצבה תחילה","Apply or cancel placement first"));return;}
        loadPage(n,null,true);
    }
    void loadPage(int n,RectF hit,boolean reset){
        job(()->{
            Frame p=new Frame();
            p.bmp=Kit.render(current,n,Math.max(1300,Math.min(2450,getResources().getDisplayMetrics().heightPixels)));
            p.w=p.bmp.getWidth();p.h=p.bmp.getHeight();
            try(PDDocument d=Kit.load(current)){
                Kit.Box box=new Kit.Box(d.getPage(n));p.w=box.w;p.h=box.h;
                p.links=Kit.links(d,n);
                for(com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAnnotation annotation:d.getPage(n).getAnnotations()){
                    if(annotation instanceof com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAnnotationText&&annotation.getRectangle()!=null)p.notes.add(box.link(annotation.getRectangle()));
                }
                Kit.Lines lines=new Kit.Lines(null);lines.read(d,n);p.links.addAll(lines.hits);
            }catch(Exception ignored){}
            return p;
        },p->{index=n;updateTitle();view.image=p.bmp;view.ptWidth=p.w;view.ptHeight=p.h;view.links=p.links;view.notes=p.notes;view.highlight=hit;
            if(reset)view.fit();view.invalidate();});
    }
    File temp(String ext)throws IOException{return File.createTempFile("edit-",ext,folder);}
    void start(File f,String label,int count,boolean fresh){
        name=label;current=f;total=count;dirty=fresh;index=0;editor();
    }
    void blank(){job(()->{File f=temp(".pdf");try(PDDocument d=new PDDocument()){d.addPage(new PDPage(PDRectangle.A4));d.save(f);}return f;},f->start(f,s("מסמך חדש.pdf","New PDF.pdf"),1,true));}
    void modify(Mutation mut,int next){
        job(()->{
            File f=temp(".pdf");
            try(PDDocument d=Kit.load(current)){mut.change(d);d.save(f);}
            int count=Kit.probe(f);return new Object[]{f,count};
        },a->{undo.push(current);while(undo.size()>12)undo.removeLast().delete();while(!redo.isEmpty())redo.pop().delete();
            current=(File)a[0];total=(int)a[1];dirty=true;loadPage(Math.min(total-1,next),null,next!=index);});
    }
    void history(ArrayDeque<File> from,ArrayDeque<File> to){
        if(from.isEmpty()){toast(s("אין עוד פעולות","No more actions"));return;}
        job(()->Kit.probe(from.peek()),count->{total=count;to.push(current);current=from.pop();dirty=true;go(Math.min(index,total-1));});
    }
    @Override public void onBackPressed(){
        if(busy)return;
        if(full){fullscreen(false);return;}
        if(view!=null&&view.mode!=0){toolsBar();return;}
        if(current!=null)leave();else finish();
    }
    void leave(){
        if(view!=null&&view.mode!=0){toolsBar();return;}
        if(!dirty){clean(folder);folder.mkdirs();home();return;}
        show(dialog(s("שינויים שלא נשמרו","Unsaved changes")).setPositiveButton(s("שמירת עותק","Save copy"),(d,i)->save())
            .setNegativeButton(s("ביטול","Cancel"),null).setNeutralButton(s("סגור ללא שמירה","Discard"),(d,i)->{dirty=false;leave();}));
    }
    static final int OPEN=11, MERGE=12, COMPARE=13, IMAGE=14, STAMP=15, SIGNATURE=16, CAMERA=17, OUTPUT=18, QRFILE=19;
    void launch(Intent intent,int code){
        try{if(code==0)startActivity(intent);else startActivityForResult(intent,code);}
        catch(Exception ex){toast(s("אין במכשיר יישום מתאים","No app available for this action"));}
    }
    void pick(int code){
        Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType(code==QRFILE?"*/*":code>=IMAGE?"image/*":"application/pdf");
        if(code==MERGE||code==IMAGE)intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
        launch(intent,code);
    }
    void capture(){
        try{
            camera=Exchange.create(this,true);
            Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT,camera).addFlags(3);
            i.setClipData(ClipData.newRawUri("photo",camera));launch(i,CAMERA);
        }catch(Exception e){error(e);}
    }
    protected void onActivityResult(int code,int result,Intent data){
        super.onActivityResult(code,result,data);if(result!=RESULT_OK)return;
        if(code==CAMERA&&camera!=null){photo(camera,IMAGE);return;}
        if(data==null)return;
        ArrayList<Uri> uris=new ArrayList<>();
        if(data.getClipData()!=null&&(code==IMAGE||code==MERGE)){ClipData clip=data.getClipData();for(int n=0;n<clip.getItemCount();n++)uris.add(clip.getItemAt(n).getUri());}
        else uris.add(data.getData());
        if(uris.isEmpty())return;
        for(Uri uri:uris)if(uri==null||!"content".equals(uri.getScheme())||"il.co.omers.pdf.files".equals(uri.getAuthority()))return;
        Uri uri=uris.get(0);
        switch(code){
            case OPEN:open(uri);break;
            case OUTPUT:
                if(outgoing==null)return;
                if(uri.equals(source)){toast(s("יש לבחור שם קובץ חדש","Choose a different file name"));return;}
                job(()->{try(InputStream in=new FileInputStream(outgoing);OutputStream out=getContentResolver().openOutputStream(uri,"wt")){Kit.copy(in,out);}return true;},
                    ok->{if(saveDocument){dirty=false;updateTitle();remember(uri,label(uri));}outgoing=null;toast(s("נשמר בהצלחה","Saved"));});break;
            case MERGE:modify(d->{for(Uri u:uris){File f=read(u);try(PDDocument other=Kit.load(f)){new PDFMergerUtility().appendDocument(d,other);}finally{f.delete();}}},total);break;
            case COMPARE:new Tools(this).compare(uri);break;
            case QRFILE:job(()->{try(InputStream in=getContentResolver().openInputStream(uri)){byte[] bytes=new byte[1401];int n=0,k;
                while(n<bytes.length&&(k=in.read(bytes,n,bytes.length-n))>0)n+=k;
                if(n>1400)throw new IOException(s("קובץ גדול מדי לקוד QR. השתמש בקישור.","File too large for QR. Use a link."));
                return Kit.qr("data:application/octet-stream;base64,"+android.util.Base64.encodeToString(bytes,0,n,2));}},this::qrResult);break;
            case IMAGE:images(uris);break;
            default:photo(uri,code);
        }
    }
    String label(Uri uri){
        try(Cursor c=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(c!=null&&c.moveToFirst()&&!c.isNull(0))return c.getString(0);
        }catch(Exception ignored){}return "Document.pdf";
    }
    File read(Uri uri)throws Exception{
        File f=temp(".pdf");
        try(InputStream in=getContentResolver().openInputStream(uri);OutputStream out=new FileOutputStream(f)){Kit.copy(in,out);}
        return f;
    }
    void open(Uri uri){job(()->read(uri),file->{source=uri;readPdf(file,uri,"");});}
    void readPdf(File file,Uri uri,String pass){
        job(()->{
            File f=file;
            try(PDDocument d=PDDocument.load(file,pass,com.tom_roush.pdfbox.io.MemoryUsageSetting.setupMixed(24L<<20))){
                if(d.isEncrypted()){
                    if(!d.getCurrentAccessPermission().isOwnerPermission()||pass.isEmpty())throw new SecurityException("Owner password");
                    f=temp(".pdf");d.setAllSecurityToBeRemoved(true);d.save(f);
                }
            }
            return new Object[]{f,Kit.probe(f),label(uri)};
        },v->{password=pass;remember(uri,(String)v[2]);start((File)v[0],(String)v[2],(int)v[1],false);},ex->{
            if(ex instanceof InvalidPasswordException||ex instanceof SecurityException)prompt(s("סיסמת בעל המסמך","Owner password"),"",true,p->readPdf(file,uri,p));
            else error(ex);
        });
    }
    Bitmap bitmap(Uri uri)throws Exception{
        BitmapFactory.Options o=new BitmapFactory.Options();o.inJustDecodeBounds=true;
        try(InputStream in=getContentResolver().openInputStream(uri)){BitmapFactory.decodeStream(in,null,o);}
        o.inJustDecodeBounds=false;o.inSampleSize=1;
        while(Math.max(o.outHeight,o.outWidth)/o.inSampleSize>2600)o.inSampleSize*=2;
        Bitmap b;try(InputStream in=getContentResolver().openInputStream(uri)){b=BitmapFactory.decodeStream(in,null,o);}
        if(b==null)throw new IOException(s("התמונה אינה נתמכת","Unsupported image"));
        try(InputStream in=getContentResolver().openInputStream(uri)){
            android.media.ExifInterface ex=new android.media.ExifInterface(in);
            int r=ex.getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION,1);
            if(r==3||r==6||r==8){Matrix m=new Matrix();m.postRotate(r==3?180:r==6?90:270);b=Bitmap.createBitmap(b,0,0,b.getWidth(),b.getHeight(),m,true);}
        }catch(IOException ignored){}
        return b;
    }
    void images(List<Uri> inputs){
        Mutation m=d->{for(Uri u:inputs){Bitmap b=bitmap(u);boolean wide=b.getWidth()>b.getHeight();Kit.imagePage(d,b,wide?842:595,wide?595:842,.93f);b.recycle();}};
        if(current!=null)modify(m,total);
        else job(()->{File f=temp(".pdf");try(PDDocument d=new PDDocument()){m.change(d);d.save(f);}return f;},f->start(f,"Scan.pdf",inputs.size(),true));
    }
    void photo(Uri u,int code){
        if(code==IMAGE){images(Collections.singletonList(u));return;}
        job(()->bitmap(u),b->{if(code==SIGNATURE)list(s("תמונת חתימה","Signature image"),new String[]{s("הסר רקע לבן","Remove white background"),s("השאר רקע","Keep background")},i->signature(Sign.trim(b,i==0)));
            else place(b,.45f);});
    }
    String base(){return name==null?"PDFEditorHE":name.replaceFirst("(?i)\\.pdf$","").replaceAll("[/\\\\]","_");}
    void output(File f,String mime,String filename,boolean doc){
        if(!doc&&!password.isEmpty()){
            confirm(s("קובץ הייצוא יהיה ללא סיסמה. להמשיך?","The export will be unprotected. Continue?"),()->writeOutput(f,mime,filename,doc));
        }else writeOutput(f,mime,filename,doc);
    }
    void writeOutput(File f,String mime,String filename,boolean doc){
        outgoing=f;saveDocument=doc;outType=mime;
        launch(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType(mime).addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,filename),OUTPUT);
    }
    void save(){savePdf(false);}
    void savePdf(boolean share){
        if(view.stamp!=null){toast(s("לחץ על אישור להצבת התמונה","Apply placement first"));return;}
        job(()->{
            File f=current;
            if(!password.isEmpty()){
                f=temp(".pdf");try(PDDocument d=Kit.load(current)){Kit.protect(d,password);d.save(f);}
            }
            if(share){
                Uri uri=Exchange.create(this,false);
                try(InputStream in=new FileInputStream(f);OutputStream out=new FileOutputStream(Exchange.file(this,uri))){Kit.copy(in,out);}
                return uri;
            }
            return f;
        },v->{
            if(share){
                Uri u=(Uri)v;
                Intent i=new Intent(Intent.ACTION_SEND).setType("application/pdf").putExtra(Intent.EXTRA_STREAM,u).addFlags(1);
                i.setClipData(ClipData.newRawUri("PDF",u));launch(Intent.createChooser(i,s("שיתוף","Share")),0);
            }else output((File)v,"application/pdf",base()+"-edited.pdf",true);
        });
    }
    void editMenu(){
        list(s("עריכה","Edit"),new String[]{s("הוספת טקסט","Add text"),s("עט","Pen"),s("מרקר","Highlight"),s("קו","Line"),s("מלבן","Rectangle"),s("אליפסה","Ellipse"),s("מדידה וכיול","Measure and calibrate"),s("בחירת אזור לייצוא","Select region"),s("הוספת תמונה","Add image"),s("צבע ועובי","Color and width"),s("ביטול פעולה","Undo"),s("ביצוע חוזר","Redo"),s("הערה חדשה","New note"),s("מדידת שטח מלבני","Rectangular area"),s("כיסוי לבן","White cover"),s("הערות בעמוד","Page notes")},i->{
            if(i==0)prompt(s("הוספת טקסט","Add text"),"",false,v->{if(!v.trim().isEmpty())typed(v);});
            else if(i<8){view.mode=i;bottom.removeAllViews();action(s("סיום","Done"),this::toolsBar);action(s("ביטול פעולה","Undo"),()->history(undo,redo));action(s("צבע","Color"),this::colors);toast(s("גרור על העמוד","Drag on the page"));}
            else if(i==8)pick(STAMP);else if(i==9)colors();else if(i==10)history(undo,redo);else if(i==11)history(redo,undo);
            else if(i==15)notes();
            else {
                Runnable begin=()->{view.mode=i==12?10:i==13?11:12;bottom.removeAllViews();action(s("סיום","Done"),this::toolsBar);
                    action(s("ביטול פעולה","Undo"),()->history(undo,redo));
                    toast(i==12?s("הקש במקום הרצוי להערה","Tap to place a note"):s("גרור מלבן בעמוד","Drag a rectangle"));};
                if(i==14)confirm(s("זהו כיסוי חזותי. המידע שמתחת נשאר בקובץ ואפשר לחלץ אותו. אין להשתמש להסתרת מידע רגיש.","Visual cover only. Underlying data remains recoverable. Do not use for redaction."),begin);else begin.run();
            }
        });
    }
    void typed(String v){
        try{Bitmap b=Kit.label(v,view.color,72,false);place(b,Math.min(.85f,Math.max(.08f,b.getWidth()/2600f)));}catch(Exception e){error(e);}
    }
    void notes(){
        job(()->{
            ArrayList<String> notes=new ArrayList<>();try(PDDocument d=Kit.load(current)){
                for(com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAnnotation a:d.getPage(index).getAnnotations()){
                    if(a.getContents()!=null&&!a.getContents().trim().isEmpty())notes.add(a.getContents());
                }
            }return notes;
        },items->{if(items.isEmpty())toast(s("אין הערות בעמוד","No page notes"));
            else list(s("הערות","Notes"),items.toArray(new String[0]),n->show(dialog(null).setMessage(items.get(n)).setPositiveButton(s("סגור","Close"),null)));});
    }
    void note(float x,float y){
        prompt(s("הערה חדשה","New note"),"",false,t->{
            if(t.trim().isEmpty())return;
            modify(d->{
                PDPage p=d.getPage(index); Kit.Box k=new Kit.Box(p);float side=Math.min(22,Math.min(k.w,k.h));
                float u=Math.max(0,Math.min(k.w-side,x*k.w)),v=Math.max(0,Math.min(k.h-side,(1-y)*k.h-side));
                float x0=k.x+k.a*u+k.c*v,y0=k.y+k.b*u+k.d*v;
                com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAnnotationText ann=new com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAnnotationText();
                ann.setContents(t);ann.setName("Comment");ann.setRectangle(new PDRectangle(Math.min(x0,x0+(k.a+k.c)*side),Math.min(y0,y0+(k.b+k.d)*side),side,side));
                ann.setPrinted(true);ann.constructAppearances(d);p.getAnnotations().add(ann);
            },index);
        });
    }
    void area(float squarePoints){
        String result=String.format(Locale.US,"%.2f cm²",squarePoints*Math.pow(2.54*view.mmScale/72,2));
        list(result,new String[]{s("העתקה","Copy"),s("הוספה למסמך","Place on page")},i->{if(i==0)copyText(result);else typed(result);});
    }
    void colors(){
        list(s("צבע","Color"),new String[]{s("כחול","Blue"),s("שחור","Black"),s("אדום","Red"),s("ירוק","Green"),s("סגול","Violet"),s("לבן","White")},i->{
            view.color=new int[]{0xff075bc2,0xff101827,0xffc32532,0xff137750,0xff8422af,WHITE}[i];
            list(s("עובי הקו","Stroke"),new String[]{s("דק","Thin"),s("רגיל","Normal"),s("עבה","Bold")},n->view.thickness=new float[]{1,3,6}[n]);
        });
    }
    void place(Bitmap b,float portion){
        if(b==null)return;
        view.place(b,portion);bottom.removeAllViews();
        action(s("אישור","Apply"),()->{RectF box=new RectF(view.box);Bitmap image=view.stamp;toolsBar();applyStamp(image,box);});
        action("−",()->view.scaleStamp(.82f));action("＋",()->view.scaleStamp(1.22f));
        action("↻",()->{Matrix m=new Matrix();m.postRotate(90);Bitmap old=view.stamp;
            Bitmap next=Bitmap.createBitmap(old,0,0,old.getWidth(),old.getHeight(),m,true);
            float x=view.box.centerX(),y=view.box.centerY();view.place(next,Math.min(.92f,view.box.height()*view.ptHeight/view.ptWidth));
            view.box.offset(x-.5f,y-.5f);view.clamp();});
        action(s("ביטול","Cancel"),this::toolsBar);
        toast(s("גרור למיקום הרצוי, צבוט לשינוי גודל ולחץ על אישור","Drag to place, pinch to resize and tap Apply"));
    }
    void applyStamp(Bitmap b,RectF area){modify(d->Kit.stamp(d,d.getPage(index),b,area),index);}
    void measure(float mm){
        if(mm<=0)return;
        String result=String.format(Locale.US,"%.1f mm",mm*view.mmScale);
        list(result,new String[]{s("כיול לפי אורך אמיתי במ״מ","Calibrate using known length in mm"),s("הוספה לעמוד","Add label"),s("העתקת מידה","Copy measurement"),s("איפוס כיול","Reset scale")},n->{
            if(n==0)prompt(s("אורך במ״מ","Length in mm"),"",false,v->{try{float k=Float.parseFloat(v)/mm;if(k>0&&Float.isFinite(k))view.mmScale=k;}catch(Exception ignored){}});
            else if(n==1)typed(result);else if(n==2)copyText(result);else view.mmScale=1;
        });
    }
    void region(RectF r){toolsBar();new Tools(this).region(r);}
    void copyText(String t){getSystemService(android.content.ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("PDF",t));toast(s("הועתק","Copied"));}
    void qr(){
        list(s("יצירת QR","Create QR"),new String[]{s("טקסט או קישור","Text or URL"),s("קובץ זעיר עד 1,400 בתים","Small file up to 1,400 bytes")},n->{
            if(n==1)pick(QRFILE);else prompt(s("טקסט לקידוד","QR contents"),"",false,v->{if(!v.trim().isEmpty())job(()->Kit.qr(v),this::qrResult);});
        });
    }
    void qrResult(Bitmap b){
        ImageView img=new ImageView(this);img.setImageBitmap(b);img.setAdjustViewBounds(true);img.setMaxHeight(dp(270));
        AlertDialog.Builder d=dialog("QR").setView(img).setPositiveButton("PNG",(a,i)->new Tools(this).png(b,"QR.png")).setNegativeButton(s("סגור","Close"),null);
        if(current!=null)d.setNeutralButton(s("הצבה במסמך","Place on page"),(a,i)->place(b,.28f));show(d);
    }
    void signMenu(){
        list(s("חתימות וחותמות","Signatures and stamps"),new String[]{s("ציור חתימה","Draw signature"),s("חתימות שמורות","Saved signatures"),s("ייבוא מתמונה","Import image"),s("חותמת טקסט","Text stamp"),s("תאריך היום","Today's date")},i->{
            if(i==0)drawSign();else if(i==1)savedSigns();else if(i==2)pick(SIGNATURE);
            else if(i==3)prompt(s("תוכן החותמת","Stamp text"),"",false,x->{if(!x.isEmpty())signature(Kit.label(x,view.color,64,false));});
            else typed(new java.text.SimpleDateFormat("dd/MM/yyyy",Locale.US).format(new Date()));
        });
    }
    void drawSign(){
        Sign pad=new Sign(this,view.color);LinearLayout l=sheet();add(l,pad,-1,185,0);gap(l,6);
        pair(l,s("בטל קו","Undo line"),pad::undo,s("נקה","Clear"),pad::clear);
        l.addView(text(s("חתימה חזותית הניתנת להעתקה","Visual signature • can be copied"),13,soft,false));
        show(dialog(s("צייר חתימה","Draw your signature")).setView(scroll(l)).setNegativeButton(s("ביטול","Cancel"),null)
            .setPositiveButton(s("המשך","Next"),(d,i)->signature(pad.ink())));
    }
    void signature(Bitmap b){
        if(b==null){toast(s("לא נמצאה חתימה","No signature found"));return;}
        ImageView img=new ImageView(this);img.setImageBitmap(b);img.setBackgroundColor(WHITE);img.setAdjustViewBounds(true);img.setMaxHeight(dp(175));
        show(dialog(s("הוספת חתימה","Place signature")).setView(img).setPositiveButton(s("הצבה","Place"),(d,i)->place(b,.32f))
            .setNeutralButton(s("שמירה והצבה","Save and place"),(d,i)->prompt(s("שם חדש לחתימה","New signature name"),"",false,v->{
                String key=v.trim();
                if(key.isEmpty()||Sign.vault(this).contains(key)){toast(s("בחר שם חדש","Use a new name"));signature(b);return;}
                job(()->{Sign.save(this,key,b);return b;},image->place(image,.32f));}))
            .setNegativeButton(s("ביטול","Cancel"),null));
    }
    void savedSigns(){
        String[] names=Sign.vault(this).getAll().keySet().toArray(new String[0]);Arrays.sort(names);
        if(names.length==0){toast(s("עדיין אין חתימות שמורות","No saved signatures"));return;}
        list(s("חתימות שמורות","Saved signatures"),names,n->list(names[n],new String[]{s("הצבה במסמך","Place on page"),s("מחיקה","Delete")},i->{
            if(i==0)job(()->Sign.read(this,names[n]),b->place(b,.32f));
            else confirm(s("למחוק את התבנית?","Delete template?"),()->Sign.vault(this).edit().remove(names[n]).apply());
        }));
    }
    void pages(){
        list(s("ניהול עמודים","Manage pages"),new String[]{s("עבור לעמוד","Go to page"),s("סיבוב ימינה","Rotate right"),s("סיבוב שמאלה","Rotate left"),s("העברת עמוד למיקום אחר","Move page"),s("הוספת עמוד ריק","Insert blank page"),s("צירוף מסמכי PDF","Merge PDFs"),s("הוספת עמודים מתמונות","Append images"),s("סריקה במצלמה","Camera scan"),s("חילוץ עמודים","Extract pages"),s("סימניות ותוכן עניינים","Bookmarks and contents"),s("מחיקת עמוד","Delete page")},n->{
            if(n==0)counter.performClick();
            if(n==1||n==2)modify(d->{PDPage p=d.getPage(index);p.setRotation((p.getRotation()+(n==1?90:270))%360);},index);
            if(n==3)prompt(s("מספר עמוד חדש","New page position"),""+(index+1),false,t->{
                try{int pos=Integer.parseInt(t)-1;
                    if(pos<0||pos>=total||pos==index)return;
                    modify(d->{PDPage p=d.getPage(index);PDPage ref=d.getPage(pos);
                        p.setResources(p.getResources());p.setMediaBox(p.getMediaBox());p.setCropBox(p.getCropBox());p.setRotation(p.getRotation());
                        d.removePage(index);
                        if(pos>index)d.getPages().insertAfter(p,ref);else d.getPages().insertBefore(p,ref);
                    },pos);
                }catch(Exception ignored){}
            });
            if(n==4)modify(d->d.getPages().insertAfter(new PDPage(PDRectangle.A4),d.getPage(index)),index+1);
            if(n==5)pick(MERGE);if(n==6)pick(IMAGE);if(n==7)capture();if(n==8)new Tools(this).extract();
            if(n==9)bookmarks();
            if(n==10){if(total<2){toast(s("יש להשאיר עמוד אחד לפחות","Keep at least one page"));return;}
                confirm(s("למחוק עמוד ","Delete page ")+(index+1)+"?",()->modify(d->d.removePage(index),index));}
        });
    }
    void bookmarks(){
        job(()->{try(PDDocument d=Kit.load(current)){return Kit.bookmarks(d);}},items->{
            ArrayList<String> opts=new ArrayList<>();opts.add(s("＋ הוספת סימנייה","＋ Add bookmark"));opts.add(s("יצירת תוכן עניינים מקושר","Insert linked contents"));
            for(Kit.Hit h:items)opts.add((h.page+1)+"   ·   "+h.text);
            list(s("סימניות","Bookmarks"),opts.toArray(new String[0]),n->{
                if(n==0)prompt(s("שם סימנייה","Bookmark name"),s("עמוד ","Page ")+(index+1),false,t->{if(!t.trim().isEmpty())modify(d->Kit.bookmark(d,index,t),index);});
                else if(n==1)modify(Kit::contents,0);else go(items.get(n-2).page);
            });
        });
    }
    void search(){prompt(s("חיפוש במסמך","Find in document"),"",false,v->{if(!v.trim().isEmpty())searchFor(v.trim());});}
    void searchFor(String query){
        job(()->{try(PDDocument d=Kit.load(current)){
            Kit.Lines l=new Kit.Lines(query);
            for(int n=0;n<total&&l.hits.size()<400;n++){
                int previous=l.hits.size();String text=l.read(d,n);
                if(previous==l.hits.size()&&text.toLowerCase().contains(query.toLowerCase()))l.hits.add(new Kit.Hit(n,query));
            }return l.hits;
        }},items->{
            if(items.isEmpty()){toast(s("לא נמצאו תוצאות בשכבת הטקסט","No matches in the text layer"));return;}
            ArrayList<String> options=new ArrayList<>();for(Kit.Hit h:items)options.add(s("עמוד ","Page ")+(h.page+1)+"  ·  "+h.text);
            list(query,options.toArray(new String[0]),i->{
                Kit.Hit h=items.get(i);
                if(h.rect==null||h.rect.isEmpty()){go(h.page);return;}
                list(h.text,new String[]{s("הצגה בעמוד","Show on page"),s("כיסוי בטקסט חדש","Cover with new text")},k->{
                    if(k==0)loadPage(h.page,h.rect,true);
                    else prompt(s("כיסוי חזותי בלבד • הטקסט המקורי נשאר ניתן לחילוץ","Visual only • original text is still extractable"),"",false,v->{
                        if(!v.isEmpty())modify(d->Kit.stamp(d,d.getPage(h.page),Kit.label(v,view.color,72,true),h.rect),h.page);
                    });
                });
            });
        });
    }
}
