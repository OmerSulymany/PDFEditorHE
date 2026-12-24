package il.co.omers.pdf;
import android.app.*;
import android.graphics.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.print.*;
import java.io.*;
import java.util.*;
import com.tom_roush.pdfbox.pdmodel.*;
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle;
import com.tom_roush.pdfbox.pdmodel.graphics.form.PDFormXObject;
import com.tom_roush.pdfbox.pdmodel.graphics.image.*;
import com.tom_roush.pdfbox.multipdf.LayerUtility;
import com.tom_roush.harmony.awt.geom.AffineTransform;
import com.tom_roush.pdfbox.util.Matrix;
import static il.co.omers.pdf.Main.*;

final class Print {
    Main m;
    String s(String a,String b){return m.s(a,b);}
    Print(Main m){this.m=m;rtl=m.he;}
    LinearLayout l;
    int mode,pass,group,number,parity,paper,scale;
    boolean rtl,reverse,marks,gray,flat,landscape,faded;
    float margin=8,gap=4;
    String range="",water="",cover="";
    Spinner choice(String label,String[] choices,int current){
        LinearLayout row=m.row();
        m.add(row,m.text(label,14,m.soft,true),0,-2,2);
        Spinner spinner=new Spinner(m);
        ArrayAdapter<String> a=new ArrayAdapter<String>(m,android.R.layout.simple_spinner_dropdown_item,choices){
            public View getView(int n,View v,ViewGroup p){return m.text(getItem(n),15,m.accent,true);}
        };
        spinner.setAdapter(a);spinner.setSelection(current);spinner.setBackground(m.round(m.panel,10));
        m.add(row,spinner,0,48,3);l.addView(row);m.gap(l,6);return spinner;
    }
    CheckBox check(String name,boolean v){CheckBox c=new CheckBox(m);c.setText(name);c.setTextColor(m.fg);c.setChecked(v);l.addView(c);return c;}
    void show(){
        l=m.sheet();
        String[] labels={s("עמוד רגיל","Single page"),s("חוברת","Booklet"),s("2 בדף","2 per side"),s("4 בדף","4 per side"),s("6 בדף","6 per side"),s("9 בדף","9 per side"),s("16 בדף","16 per side"),s("שניים לחיתוך","Two copies"),s("פוסטר 2×2","Poster 2×2"),s("פוסטר 3×3","Poster 3×3")};
        Spinner type=choice(s("מצב","Mode"),labels,mode);
        Spinner size=choice(s("נייר","Paper"),new String[]{"A4","A3","Letter","A5"},paper);
        EditText pages=m.input(s("כל העמודים  /  1-4, 7","All pages / 1-4, 7"),range);l.addView(pages);
        Spinner binding=choice(s("כריכה וסדר","Binding"),new String[]{s("מימין","Right"),s("משמאל","Left")},rtl?0:1);
        Spinner section=choice(s("קונטרסים","Sections"),new String[]{s("חוברת אחת","One booklet"),"8","16","32"},group);
        Spinner turn=choice(s("סבב","Pass"),new String[]{s("כל הצדדים","All sides"),s("חזיתות","Fronts"),s("גב","Backs"),s("גב הפוך","Reverse backs")},pass);
        TextView tip=m.text(s("לחוברת עברית בחר כריכה מימין. בחלון המדפסת בחר דו־צדדי והיפוך בקצה הקצר, עמוד אחד בגיליון.","Use short-edge duplex and one page per sheet in the printer dialog. For Hebrew use right binding."),14,m.soft,false);
        l.addView(tip);CheckBox wide=check(s("נייר לרוחב","Landscape"),landscape);
        Spinner filter=choice(s("סינון","Filter"),new String[]{s("הכול","All"),s("אי־זוגיים","Odd"),s("זוגיים","Even")},parity);
        Spinner num=choice(s("מספור","Numbers"),new String[]{s("ללא","None"),"1, 2, 3","א׳, ב׳, ג׳"},number);
        Spinner fit=choice(s("קנה מידה","Scale"),new String[]{s("התאם","Fit"),"100%","90%","75%","50%"},scale);
        EditText title=m.input(s("כותרת לשער חוברת","Booklet cover title"),cover);l.addView(title);
        EditText mark=m.input(s("סימן מים","Watermark"),water);l.addView(mark);
        l.addView(m.text(s("שוליים ומרווח פנימי במ״מ","Margin and gutter in mm"),14,m.soft,false));
        LinearLayout margins=m.row();EditText pad=m.input("mm",""+margin),g=m.input("mm",""+gap);
        for(EditText t:new EditText[]{pad,g}){t.setInputType(8194);m.add(margins,t,0,-2,1);}l.addView(margins);
        CheckBox rev=check(s("סדר הפוך","Reverse order"),reverse),lines=check(s("סימני חיתוך וקיפול","Trim and fold marks"),marks),
            mono=check(s("גווני אפור","Grayscale"),gray),light=check(s("חיסכון בדיו","Lighten ink"),faded),
            raster=check(s("הדפס כתמונה כולל הערות","Print as image with annotations"),flat);
        TextView hint=m.text(s("עותקים וגימור נבחרים בחלון המדפסת. הייצוא יוצר PDF להדפסה ללא הגנת סיסמה.","Choose copies in the system dialog. Print-ready exports are not password protected."),13,m.soft,false);l.addView(hint);
        Runnable visibility=()->{
            boolean book=type.getSelectedItemPosition()==1;
            for(View v:new View[]{(View)section.getParent(),(View)turn.getParent(),title,tip})v.setVisibility(book?0:8);
            wide.setVisibility(book?8:0);
        };
        type.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){
            public void onItemSelected(AdapterView<?> p,View v,int i,long id){visibility.run();}
            public void onNothingSelected(AdapterView<?> p){}
        });visibility.run();
        Runnable read=()->{
            mode=type.getSelectedItemPosition();paper=size.getSelectedItemPosition();rtl=binding.getSelectedItemPosition()==0;
            group=section.getSelectedItemPosition();pass=mode==1?turn.getSelectedItemPosition():0;
            range=pages.getText().toString();number=num.getSelectedItemPosition();parity=filter.getSelectedItemPosition();scale=fit.getSelectedItemPosition();
            cover=title.getText().toString().trim();water=mark.getText().toString().trim();margin=amount(pad,8);gap=amount(g,4);
            reverse=rev.isChecked();marks=lines.isChecked();gray=mono.isChecked();flat=raster.isChecked();landscape=wide.isChecked();faded=light.isChecked();
        };
        m.pair(l,s("שמור פרופיל","Save preset"),()->{read.run();profile(true);},s("טען פרופיל","Load preset"),()->{if(profile(false)){settings.dismiss();show();}});
        settings=m.show(m.dialog(s("הדפסה וייצוא","Print and export")).setView(m.scroll(l)).setPositiveButton(s("תצוגה מקדימה","Preview"),(d,i)->{read.run();generate(false);})
            .setNeutralButton(s("דף ניסיון","Fold test"),(d,i)->{read.run();generate(true);}).setNegativeButton(s("ביטול","Cancel"),null));
    }
    AlertDialog settings;
    float amount(EditText t,float def){try{return Math.min(30,Math.max(0,Float.parseFloat(t.getText().toString())));}catch(Exception e){return def;}}
    boolean profile(boolean save){
        android.content.SharedPreferences p=m.getSharedPreferences("print",0);
        if(save){
            p.edit().putInt("mode",mode).putInt("size",paper).putInt("group",group).putInt("number",number).putInt("scale",scale)
                .putBoolean("rtl",rtl).putBoolean("gray",gray).putBoolean("flat",flat).putBoolean("light",faded).putBoolean("marks",marks)
                .putBoolean("wide",landscape).putFloat("pad",margin).putFloat("gap",gap).apply();
            m.toast(s("נשמר ללא טווחי עמודים וטקסט","Saved without ranges and text"));return true;
        }
        if(!p.contains("mode")){m.toast(s("אין פרופיל שמור","No preset saved"));return false;}
        mode=p.getInt("mode",0);paper=p.getInt("size",0);group=p.getInt("group",0);number=p.getInt("number",0);scale=p.getInt("scale",0);
        rtl=p.getBoolean("rtl",m.he);gray=p.getBoolean("gray",false);flat=p.getBoolean("flat",false);faded=p.getBoolean("light",false);
        marks=p.getBoolean("marks",false);landscape=p.getBoolean("wide",false);margin=p.getFloat("pad",8);gap=p.getFloat("gap",4);pass=0;return true;
    }
    void generate(boolean test){
        m.job(()->compose(test),f->preview(f,test||mode==1||landscape,(test||mode==1)&&pass==0),e->{m.error(e);show();});
    }
    File compose(boolean test)throws Exception{
        boolean book=test||mode==1;
        boolean wide=book||landscape;
        float a=new float[]{595,842,612,420}[paper],b=new float[]{842,1191,792,595}[paper];
        float w=wide?b:a,h=wide?a:b,pad=margin*72/25.4f,space=gap*72/25.4f;
        int cols=book?2:new int[]{1,2,2,2,2,3,4,2,1,1}[mode],rows=book?1:new int[]{1,1,1,2,3,3,4,1,1,1}[mode];
        int tiles=!book&&mode>=8?mode-6:1;
        if(!book&&wide&&rows>cols){int tmp=rows;rows=cols;cols=tmp;}
        List<Integer> pages=test?new ArrayList<>(Arrays.asList(0,1,2,3)):LayoutPlan.range(range,m.total,parity,reverse);
        if(!test&&book&&!cover.isEmpty())pages.add(0,-2);
        List<int[]> sides=book?LayoutPlan.book(pages,rtl,new int[]{0,8,16,32}[group],pass):LayoutPlan.grid(pages,rtl,cols,rows,mode==7);
        float cw=(w-2*pad-space*(cols-1))/cols,ch=(h-2*pad-space*(rows-1))/rows;
        if(cw<30||ch<30)throw new IOException(s("יש להקטין את השוליים","Reduce margins or gap"));
        File out=m.temp(".pdf");
        try(PDDocument src=Kit.load(m.current);PDDocument doc=new PDDocument()){
            LayerUtility util=new LayerUtility(doc);
            HashMap<Integer,PDFormXObject> cache=new HashMap<>();
            PDImageXObject watermark=water.isEmpty()||test?null:LosslessFactory.createFromImage(doc,Kit.label(water,0x469098a9,94,false));
            for(int[] side:sides)for(int tile=0;tile<tiles*tiles;tile++){
                PDPage p=new PDPage(new PDRectangle(w,h));doc.addPage(p);
                try(PDPageContentStream c=new PDPageContentStream(doc,p)){
                    for(int i=0;i<side.length;i++){
                        int n=side[i];if(n==-1)continue;
                        float left=pad+(i%cols)*(cw+space),bottom=h-pad-(1+i/cols)*ch-(i/cols)*space;
                        float ih=ch-(number>0&&!test?16:0);
                        c.saveGraphicsState();
                        c.addRect(left,bottom,cw,ch);c.clip();
                        if(n==-2||test){
                            String text=test?"↑  "+(n+1)+"  ↑":cover;
                            PDImageXObject label=LosslessFactory.createFromImage(doc,Kit.label(text,0xff152e57,100,false));
                            place(c,label,left,bottom,cw,ch,test?.56f:.87f);
                        }else{
                            PDPage original=src.getPage(n);Kit.Box k=new Kit.Box(original);
                            float f=Math.min(cw/k.w,ih/k.h);
                            if(scale==1)f=1;else if(scale>1)f*=new float[]{1,1,.9f,.75f,.5f}[scale];
                            f*=tiles;
                            float x=left+(cw*tiles-k.w*f)/2-(tile%tiles)*cw;
                            float y=bottom+ch-ih+(ih*tiles-k.h*f)/2-(tiles-1-tile/tiles)*ih;
                            c.saveGraphicsState();c.addRect(left,bottom+ch-ih,cw,ih);c.clip();
                            if(flat||gray||faded){
                                Bitmap bit=Kit.render(m.current,n,tiles>1?2600:1800);
                                if(gray||faded){
                                    ColorMatrix cm=new ColorMatrix();if(gray)cm.setSaturation(0);
                                    if(faded)cm.postConcat(new ColorMatrix(new float[]{.72f,0,0,0,71,0,.72f,0,0,71,0,0,.72f,0,71,0,0,0,1,0}));
                                    Bitmap dest=Bitmap.createBitmap(bit.getWidth(),bit.getHeight(),Bitmap.Config.ARGB_8888);Paint paint=new Paint();
                                    paint.setColorFilter(new ColorMatrixColorFilter(cm));new Canvas(dest).drawBitmap(bit,0,0,paint);bit.recycle();bit=dest;
                                }
                                c.drawImage(JPEGFactory.createFromImage(doc,bit,.91f),x,y,k.w*f,k.h*f);bit.recycle();
                            }else{
                                PDFormXObject form=cache.get(n);
                                if(form==null){
                                    form=util.importPageAsForm(src,n);form.setMatrix(new AffineTransform());form.setBBox(original.getCropBox());cache.put(n,form);
                                }
                                c.transform(new Matrix(k.a*f,k.c*f,k.b*f,k.d*f,x-f*(k.a*k.x+k.b*k.y),y-f*(k.c*k.x+k.d*k.y)));
                                c.drawForm(form);
                            }
                            c.restoreGraphicsState();
                            if(number>0){
                                PDImageXObject num=LosslessFactory.createFromImage(doc,Kit.label(number==2?LayoutPlan.hebrew(n+1):""+(n+1),0xff303b53,54,false));
                                place(c,num,left,bottom,cw,16,.90f);
                            }
                            if(watermark!=null)place(c,watermark,left,bottom,cw,ch,.68f);
                        }
                        c.restoreGraphicsState();
                    }
                    if(test||marks){
                        c.setLineWidth(.55f);c.setStrokingColor(.4f);
                        for(int j=1;j<cols;j++){float x=pad+j*(cw+space)-space/2;c.moveTo(x,3);c.lineTo(x,13);c.moveTo(x,h-3);c.lineTo(x,h-13);}
                        for(int j=1;j<rows;j++){float y=pad+j*(ch+space)-space/2;c.moveTo(3,y);c.lineTo(13,y);c.moveTo(w-3,y);c.lineTo(w-13,y);}
                        c.stroke();
                    }
                }
            }
            doc.save(out);
        }
        Kit.probe(out);return out;
    }
    static void place(PDPageContentStream c,PDImageXObject img,float x,float y,float w,float h,float ratio)throws Exception{
        float s=ratio*Math.min(w/img.getWidth(),h/img.getHeight()),iw=img.getWidth()*s,ih=img.getHeight()*s;
        c.drawImage(img,x+(w-iw)/2,y+(h-ih)/2,iw,ih);
    }
    void preview(File f,boolean wide,boolean duplex){
        m.job(()->Kit.probe(f),total->{
            LinearLayout block=m.sheet();ImageView img=new ImageView(m);img.setScaleType(ImageView.ScaleType.FIT_CENTER);
            m.add(block,img,-1,Math.max(112,Math.min(365,(int)(m.getResources().getDisplayMetrics().heightPixels/m.getResources().getDisplayMetrics().density)-350)),0);
            LinearLayout buttons=m.row();TextView count=m.text("",16,m.fg,true);count.setGravity(Gravity.CENTER);
            int[] page={0};
            Runnable render=()->{count.setText((page[0]+1)+" / "+total);m.job(()->Kit.render(f,page[0],1400),img::setImageBitmap);};
            m.add(buttons,m.btn(s("הקודם","Prev"),()->{if(page[0]>0){page[0]--;render.run();}}),0,-2,1);
            m.add(buttons,count,0,-2,1);
            m.add(buttons,m.btn(s("הבא","Next"),()->{if(page[0]+1<total){page[0]++;render.run();}}),0,-2,1);block.addView(buttons);
            if(duplex)block.addView(m.text(s("ודא היפוך בקצה הקצר במדפסת","Check short-edge duplex"),14,m.fg,true));
            m.show(m.dialog(s("תצוגה מקדימה","Preview")).setView(m.scroll(block))
                .setPositiveButton(s("הדפסה","Print"),(d,i)->print(f,total,wide,duplex))
                .setNeutralButton("PDF",(d,i)->m.output(f,"application/pdf",m.base()+"-print.pdf",false))
                .setNegativeButton(s("הגדרות","Settings"),(d,i)->show()));
            render.run();
        });
    }
    void print(File file,int count,boolean wide,boolean duplex){
        PrintAttributes.MediaSize size=new PrintAttributes.MediaSize[]{PrintAttributes.MediaSize.ISO_A4,PrintAttributes.MediaSize.ISO_A3,PrintAttributes.MediaSize.NA_LETTER,PrintAttributes.MediaSize.ISO_A5}[paper];
        PrintAttributes attr=new PrintAttributes.Builder().setMediaSize(wide?size.asLandscape():size.asPortrait()).setMinMargins(PrintAttributes.Margins.NO_MARGINS)
            .setColorMode(gray?PrintAttributes.COLOR_MODE_MONOCHROME:PrintAttributes.COLOR_MODE_COLOR)
            .setDuplexMode(duplex?PrintAttributes.DUPLEX_MODE_SHORT_EDGE:PrintAttributes.DUPLEX_MODE_NONE).build();
        m.getSystemService(PrintManager.class).print(m.name,new PrintDocumentAdapter(){
            public void onLayout(PrintAttributes old,PrintAttributes now,CancellationSignal cancel,LayoutResultCallback cb,Bundle extras){
                if(cancel.isCanceled())cb.onLayoutCancelled();else cb.onLayoutFinished(new PrintDocumentInfo.Builder(m.name).setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).setPageCount(count).build(),false);
            }
            public void onWrite(PageRange[] ranges,ParcelFileDescriptor fd,CancellationSignal cancel,WriteResultCallback cb){
                new Thread(()->{
                    try(OutputStream out=new ParcelFileDescriptor.AutoCloseOutputStream(fd)){
                        if(ranges.length==1&&ranges[0].getStart()==0&&ranges[0].getEnd()>=count-1){
                            try(InputStream in=new FileInputStream(file)){Kit.copy(in,out);}
                        }else try(PDDocument d=Kit.load(file)){
                            for(int n=count-1;n>=0&&!cancel.isCanceled();n--){
                                boolean keep=false;for(PageRange r:ranges)if(n>=r.getStart()&&n<=r.getEnd())keep=true;
                                if(!keep)d.removePage(n);
                            }
                            if(!cancel.isCanceled())d.save(out);
                        }
                    }catch(Exception e){cb.onWriteFailed(s("שגיאה בהדפסה","Print error"));return;}
                    if(cancel.isCanceled())cb.onWriteCancelled();else cb.onWriteFinished(ranges);
                }).start();
            }
        },attr);
    }
}
