data sales;
  input product $ revenue;
  datalines;
Apple 120
Orange 80
Banana 100
;
run;

proc print data=sales;
run;

proc means data=sales;
  var revenue;
run;
