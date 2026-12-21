# Judge input item-067

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-067.json. Use only this file and the rubric.

=== PR (as the reviewer saw it) ===
--PR Info--

Today's Date: 2026-12-05

Title: 'feature'

Branch: 'feature'

PR Description:
======
Update service code
======


The PR code diff:
======


## File: 'ui/position.js'

@@ -142,19 +142,14 @@ 
__new hunk__
142  $.fn.position = function( options ) {
143  	if ( !options || !options.of ) {
144  		return _position.apply( this, arguments );
145  	}
146  
147  	// Make a copy, we don't want to modify arguments
148  	options = $.extend( {}, options );
149  
150  	var atOffset, targetWidth, targetHeight, targetOffset, basePosition, dimensions,
151 +		target = $( options.of ),
152  		within = $.position.getWithinInfo( options.within ),
153  		scrollInfo = $.position.getScrollInfo( within ),
154  		collision = ( options.collision || "flip" ).split( " " ),
155  		offsets = {};
__old hunk__
 $.fn.position = function( options ) {
 	if ( !options || !options.of ) {
 		return _position.apply( this, arguments );
 	}
 
 	// Make a copy, we don't want to modify arguments
 	options = $.extend( {}, options );
 
 	var atOffset, targetWidth, targetHeight, targetOffset, basePosition, dimensions,
-
-		// Make sure string options are treated as CSS selectors
-		target = typeof options.of === "string" ?
-			$( document ).find( options.of ) :
-			$( options.of ),
-
 		within = $.position.getWithinInfo( options.within ),
 		scrollInfo = $.position.getScrollInfo( within ),
 		collision = ( options.collision || "flip" ).split( " " ),
 		offsets = {};


## File: 'ui/widgets/dialog.js'

@@ -320,28 +320,29 @@ $.widget( "ui.dialog", {
__new hunk__
320  			hasFocus = this.uiDialogTitlebarClose.filter( ":tabbable" );
321  		}
322  		if ( !hasFocus.length ) {
323  			hasFocus = this.uiDialog;
324  		}
325  		hasFocus.eq( 0 ).trigger( "focus" );
326  	},
327  
328 +	_restoreTabbableFocus: function() {
329 +		var activeElement = $.ui.safeActiveElement( this.document[ 0 ] ),
330 +			isActive = this.uiDialog[ 0 ] === activeElement ||
331 +				$.contains( this.uiDialog[ 0 ], activeElement );
332 +		if ( !isActive ) {
333 +			this._focusTabbable();
334  		}
335 +	},
336 +
337 +	_keepFocus: function( event ) {
338  		event.preventDefault();
339 +		this._restoreTabbableFocus();
340  
341  		// support: IE
342  		// IE <= 8 doesn't prevent moving focus even with event.preventDefault()
343  		// so we check again later
344 +		this._delay( this._restoreTabbableFocus );
345  	},
346  
347  	_createWrapper: function() {
348  		this.uiDialog = $( "<div>" )
__old hunk__
 			hasFocus = this.uiDialogTitlebarClose.filter( ":tabbable" );
 		}
 		if ( !hasFocus.length ) {
 			hasFocus = this.uiDialog;
 		}
 		hasFocus.eq( 0 ).trigger( "focus" );
 	},
 
-	_keepFocus: function( event ) {
-		function checkFocus() {
-			var activeElement = $.ui.safeActiveElement( this.document[ 0 ] ),
-				isActive = this.uiDialog[ 0 ] === activeElement ||
-					$.contains( this.uiDialog[ 0 ], activeElement );
-			if ( !isActive ) {
-				this._focusTabbable();
-			}
 		}
 		event.preventDefault();
-		checkFocus.call( this );
 
 		// support: IE
 		// IE <= 8 doesn't prevent moving focus even with event.preventDefault()
 		// so we check again later
-		this._delay( checkFocus );
 	},
 
 	_createWrapper: function() {
 		this.uiDialog = $( "<div>" )

@@ -848,12 +849,14 @@ $.widget( "ui.dialog", {
__new hunk__
849  		return !!$( event.target ).closest( ".ui-datepicker" ).length;
850  	},
851  
852  	_createOverlay: function() {
853  		if ( !this.options.modal ) {
854  			return;
855  		}
856  
857 +		var jqMinor = $.fn.jquery.substring( 0, 4 );
858 +
859  		// We use a delay in case the overlay is created from an
860  		// event that we're going to be cancelling (#2804)
861  		var isOpening = true;
862  		this._delay( function() {

@@ -869,12 +872,21 @@ $.widget( "ui.dialog", {
__new hunk__
872  				if ( isOpening ) {
873  					return;
874  				}
875  
876  				var instance = this._trackingInstances()[ 0 ];
877  				if ( !instance._allowInteraction( event ) ) {
878  					event.preventDefault();
879  					instance._focusTabbable();
880 +
881 +					// Support: jQuery >=3.4 <3.6 only
882 +					// Focus re-triggering in jQuery 3.4/3.5 makes the original element
883 +					// have its focus event propagated last, breaking the re-targeting.
884 +					// Trigger focus in a delay in addition if needed to avoid the issue
885 +					// See https://github.com/jquery/jquery/issues/4382
886 +					if ( jqMinor === "3.4." || jqMinor === "3.5." ) {
887 +						instance._delay( instance._restoreTabbableFocus );
888 +					}
889  				}
890  			}.bind( this ) );
891  		}
892  
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: ui/position.js
lines: 151
header: XSS Vulnerability
content:
Passing `options.of` straight to `$()` means a string that looks like HTML is parsed into elements instead of being used as a selector. If `of` comes from untrusted input (URL parameter, stored setting, data attribute), a value such as `<img src=x onerror=alert(1)>` runs script. The removed code prevented this by resolving strings with `$( document ).find()`.

--- R02 ---
file: ui/position.js
lines: 151
header: XSS Regression
content:
A string `options.of` is now passed straight to `$()`, which parses strings such as `<img src=x onerror=...>` as HTML instead of treating them as selectors. If a caller feeds `of` from user-controlled data (URL, data attribute, stored setting), this can execute script. The removed code used `$( document ).find()` for strings specifically to prevent this.

=== END OF REMARKS ===
