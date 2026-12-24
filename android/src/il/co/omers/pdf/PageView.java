package il.co.omers.pdf;

import android.graphics.*;
import android.view.*;
import java.util.*;
import static java.lang.Math.*;

final class PageView extends View {
    final Main main;
    final RectF page=new RectF();
    final Paint paint=new Paint(7);
    Bitmap image,stamp;
    RectF box,highlight;
    List<RectF> notes=Collections.emptyList();
    float zoom=1,dx,dy,downX,downY,oldX,oldY;
    int mode,color=0xff075bc2;
    float thickness=3,mmScale=1,ptWidth=595,ptHeight=842;
    boolean pinching,moved,resize,dark;
    Path path;
    final ScaleGestureDetector detector;
    final GestureDetector taps;
    List<Kit.Hit> links=Collections.emptyList();
    PageView(Main m){
        super(m);main=m;setFocusable(true);
        detector=new ScaleGestureDetector(m,new ScaleGestureDetector.SimpleOnScaleGestureListener(){
            public boolean onScale(ScaleGestureDetector d){
                float f=d.getScaleFactor();
                if(stamp!=null)scaleStamp(f);else scale(f,d.getFocusX(),d.getFocusY());return true;
            }
        });
        taps=new GestureDetector(m,new GestureDetector.SimpleOnGestureListener(){
            public boolean onDown(MotionEvent e){return true;}
            public boolean onDoubleTap(MotionEvent e){
                if(zoom>1.1f)fit();else scale(2.3f,e.getX(),e.getY());return true;
            }
            public boolean onSingleTapConfirmed(MotionEvent e){
                if(image==null||mode!=0)return false;
                float x=(e.getX()-page.left)/page.width(),y=(e.getY()-page.top)/page.height();
                for(RectF pos:notes)if(pos.contains(x,y)){main.notes();return true;}
                for(Kit.Hit h:links)if(h.rect!=null&&h.rect.contains(x,y)){main.follow(h);return true;}
                return false;
            }
        });
    }
    void fit(){zoom=1;dx=dy=0;invalidate();}
    void scale(float f,float x,float y){
        float z=max(1,min(7,zoom*f));float ratio=z/zoom;
        dx=dx*ratio+(x-getWidth()/2f)*(1-ratio);
        dy=dy*ratio+(y-getHeight()/2f)*(1-ratio);
        zoom=z;invalidate();
    }
    void clear(){mode=0;path=null;stamp=null;box=null;invalidate();}
    void place(Bitmap img,float frac){
        clear();mode=9;stamp=img;
        float w=frac,h=w*ptWidth*img.getHeight()/img.getWidth()/ptHeight;
        if(h>.85f){w*=.85f/h;h=.85f;}
        box=new RectF(.5f-w/2,.5f-h/2,.5f+w/2,.5f+h/2);fit();
    }
    void scaleStamp(float factor){
        if(box==null)return;
        float scale=min(.99f/max(box.width(),box.height()),max(.035f/max(box.width(),box.height()),factor));
        box.inset((1-scale)*box.width()/2,(1-scale)*box.height()/2);clamp();
    }
    void clamp(){
        box.offset(max(-box.left,min(0,1-box.right)),max(-box.top,min(0,1-box.bottom)));invalidate();
    }
    RectF project(RectF r){return new RectF(page.left+r.left*page.width(),page.top+r.top*page.height(),page.left+r.right*page.width(),page.top+r.bottom*page.height());}
    static final ColorMatrixColorFilter INVERT=new ColorMatrixColorFilter(new float[]{-1,0,0,0,255,0,-1,0,0,255,0,0,-1,0,255,0,0,0,1,0});
    @Override protected void onDraw(Canvas c){
        if(image==null)return;
        float sw=getWidth()-main.dp(16),sh=getHeight()-main.dp(16);
        if(sw<1||sh<1)return;
        float k=min(sw/image.getWidth(),sh/image.getHeight())*zoom;
        float w=image.getWidth()*k,h=image.getHeight()*k;
        float mx=max(0,(w-sw)*.5f),my=max(0,(h-sh)*.5f);
        dx=min(mx,max(-mx,dx));dy=min(my,max(-my,dy));
        float l=(getWidth()-w)/2+dx,t=(getHeight()-h)/2+dy;
        page.set(l,t,l+w,t+h);
        paint.setStyle(Paint.Style.FILL);paint.setColor(0x1f0d2444);c.drawRect(l+2,t+3,l+w+3,t+h+5,paint);
        paint.setAlpha(255);paint.setColorFilter(dark?INVERT:null);
        c.drawBitmap(image,null,page,paint);paint.setColorFilter(null);
        if(highlight!=null){paint.setColor(0x66ffbd00);c.drawRect(project(highlight),paint);}
        if(stamp!=null){
            RectF r=project(box);
            paint.setAlpha(255);c.drawBitmap(stamp,null,r,paint);
            paint.setColor(0xff1264dd);paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(main.dp(1));c.drawRect(r,paint);
            paint.setStyle(Paint.Style.FILL);c.drawCircle(r.right,r.bottom,main.dp(7),paint);
        }
        for(RectF pos:notes){
            RectF r=project(pos);paint.setStyle(Paint.Style.FILL);paint.setColor(0xffffca28);c.drawRoundRect(r,3,3,paint);
            paint.setColor(0xff714210);paint.setStrokeWidth(2);
            for(float i=1;i<=3;i++)c.drawLine(r.left+r.width()*.15f,r.top+i*r.height()*.25f,r.right-r.width()*.15f,r.top+i*r.height()*.25f,paint);
        }
        if(path!=null){c.save();c.clipRect(page);c.translate(l,t);c.scale(w/ptWidth,h/ptHeight);drawPath(c);c.restore();}
    }
    void drawPath(Canvas c){
        paint.setStrokeJoin(Paint.Join.ROUND);paint.setStrokeCap(Paint.Cap.ROUND);paint.setStrokeWidth(thickness);
        paint.setStyle(Paint.Style.STROKE);paint.setColor(color);
        if(mode==2){paint.setColor(0x70ffce00);paint.setStyle(Paint.Style.FILL);}
        if(mode==12){paint.setColor(Color.WHITE);paint.setStyle(Paint.Style.FILL);}
        if(mode==7||mode==11){paint.setColor(0x604892f2);paint.setStyle(Paint.Style.FILL);}
        c.drawPath(path,paint);
    }
    float x(float x){return max(0,min(1,(x-page.left)/page.width()));}
    float y(float y){return max(0,min(1,(y-page.top)/page.height()));}
    public boolean onTouchEvent(MotionEvent e){
        if(image==null||page.isEmpty()||main.busy)return true;
        float X=e.getX(),Y=e.getY();int a=e.getActionMasked();
        if(mode==0||mode==9)detector.onTouchEvent(e);
        if(mode==0)taps.onTouchEvent(e);
        if(a==0){
            moved=pinching=false;downX=oldX=X;downY=oldY=Y;
            if(mode==9){RectF r=project(box);resize=hypot(X-r.right,Y-r.bottom)<main.dp(25);}
            else if(mode>0&&page.contains(X,Y)){path=new Path();path.moveTo(x(X)*ptWidth,y(Y)*ptHeight);}
        }else if(e.getPointerCount()>1||a==MotionEvent.ACTION_CANCEL){pinching=true;path=null;}
        else if(!pinching){
            float vx=X-oldX,vy=Y-oldY;
            moved|=hypot(downX-X,downY-Y)>main.dp(5);
            if(mode==0){
                if(zoom>1.01){dx+=vx;dy+=vy;}
                else if(a==1&&max(abs(X-downX),abs(Y-downY))>main.dp(54)){
                    float direction=abs(X-downX)>abs(Y-downY)?(X-downX)*(main.he?1:-1):downY-Y;
                    main.go(main.index+(direction>0?1:-1));
                }
            }else if(mode==9){
                if(resize){RectF r=project(box);scaleStamp(1+2*(vx*r.width()+vy*r.height())/(r.width()*r.width()+r.height()*r.height()));}
                else if(!moved&&a==1){box.offset(x(X)-box.centerX(),y(Y)-box.centerY());clamp();}
                else {box.offset(vx/page.width(),vy/page.height());clamp();}
            }else if(path!=null){
                float x0=x(downX)*ptWidth,y0=y(downY)*ptHeight,x1=x(X)*ptWidth,y1=y(Y)*ptHeight;
                RectF r=new RectF(x0,y0,x1,y1);r.sort();
                if(mode==1)path.lineTo(x1,y1);
                else{
                    path.reset();
                    if(mode==3||mode==6){path.moveTo(x0,y0);path.lineTo(x1,y1);}
                    else if(mode==5)path.addOval(r,Path.Direction.CW);
                    else path.addRect(r,Path.Direction.CW);
                }
                if(a==1){
                    if(mode==10)main.note(x(X),y(Y));
                    else if(mode==11&&moved)main.area(r.width()*r.height());
                    else if(moved&&mode==6)main.measure((float)hypot(x1-x0,y1-y0)*25.4f/72);
                    else if(moved&&mode==7&&r.width()>2&&r.height()>2)main.region(new RectF(r.left/ptWidth,r.top/ptHeight,r.right/ptWidth,r.bottom/ptHeight));
                    else if(moved&&(mode<6||mode==12))commitPath();
                    path=null;
                }
            }
            oldX=X;oldY=Y;
        }
        invalidate();return true;
    }
    void commitPath(){
        RectF r=new RectF();path.computeBounds(r,true);r.inset(-thickness,-thickness);
        if(!r.intersect(0,0,ptWidth,ptHeight))return;
        float k=min(3,2100/max(r.width(),r.height()));
        Bitmap img=Bitmap.createBitmap(max(1,(int)ceil(r.width()*k)),max(1,(int)ceil(r.height()*k)),Bitmap.Config.ARGB_8888);
        Canvas out=new Canvas(img);out.scale(k,k);out.translate(-r.left,-r.top);drawPath(out);
        main.applyStamp(img,new RectF(r.left/ptWidth,r.top/ptHeight,r.right/ptWidth,r.bottom/ptHeight));
    }
}
