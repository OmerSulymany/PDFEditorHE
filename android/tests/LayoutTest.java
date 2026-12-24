package il.co.omers.pdf;
import java.util.*;

public class LayoutTest {
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] args){
        int cases=0;
        for(int len=1;len<=256;len++)for(int group:new int[]{0,8,16,32})for(boolean rtl:new boolean[]{true,false}){
            List<Integer> pages=LayoutPlan.range("",len,0,false);
            List<int[]> all=LayoutPlan.book(pages,rtl,group,0);
            List<int[]> front=LayoutPlan.book(pages,rtl,group,1);
            List<int[]> back=LayoutPlan.book(pages,rtl,group,2);
            List<int[]> reversed=LayoutPlan.book(pages,rtl,group,3);
            check(all.size()==2*((len+3)/4)&&all.size()==2*front.size()&&back.size()==reversed.size());
            for(int j=0;j<front.size();j++){
                check(Arrays.equals(front.get(j),all.get(2*j))&&Arrays.equals(back.get(j),all.get(2*j+1)));
                check(Arrays.equals(back.get(j),reversed.get(back.size()-1-j)));
            }
            for(int start=0;start<len;start+=group==0?len:group){
                int end=Math.min(len,group==0?len:start+group);
                int padded=start+4*((end-start+3)/4);
                for(int i=0;i<(padded-start)/2;i++){
                    int[] row=all.get(start/2+i);int side=rtl?i%2:1-i%2;
                    int first=start+i,last=padded-1-i;
                    check(row[side]==(first>=end?-1:first)&&row[1-side]==(last>=end?-1:last));
                }
            }
            cases++;
        }
        check(LayoutPlan.range("1-4, 7",7,1,true).equals(Arrays.asList(6,2,0)));
        check(Arrays.equals(LayoutPlan.grid(Arrays.asList(0,1,2),true,2,2,false).get(0),new int[]{1,0,-1,2}));
        check(LayoutPlan.hebrew(15).equals("ט״ו")&&LayoutPlan.hebrew(16).equals("ט״ז")&&LayoutPlan.hebrew(100).equals("ק׳"));
        System.out.println("Passed "+cases+" RTL/LTR booklet plans including manual passes, grids, ranges and Hebrew numbers");
    }
}
