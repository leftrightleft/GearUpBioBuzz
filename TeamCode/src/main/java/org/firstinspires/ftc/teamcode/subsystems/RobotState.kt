package org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems

import android.util.Log
import android.util.Size
import org.firstinspires.ftc.robotcore.external.navigation.AngleUnit
import org.firstinspires.ftc.robotcore.external.navigation.DistanceUnit
import org.firstinspires.ftc.robotcore.external.navigation.UnnormalizedAngleUnit
import org.firstinspires.ftc.teamcode.GerthaHardwareMap
import org.firstinspires.ftc.teamcode.hardware.RobotPose
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.hardware.PoseSet
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.TurretImplPID.Companion.TICKS_PER_DEGREE
import org.firstinspires.ftc.vision.VisionPortal
import org.firstinspires.ftc.vision.apriltag.AprilTagClusterDetection
import org.firstinspires.ftc.vision.apriltag.AprilTagDetection
import org.firstinspires.ftc.vision.apriltag.AprilTagProcessor
import org.firstinspires.ftc.vision.apriltag.AprilTagSingleDetection
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sin
import kotlin.math.tan

class RobotState(private val hw: GerthaHardwareMap, val isRed: Boolean = true, val isAuto: Boolean = false, val poseSet: PoseSet) {

    val cameraAngle = PI/4.0
    val xCameraOffset = 3.0 //5.5
    val yCameraOffset = 8.0
    // x means width, y means length from back

    var liveUpdate = false

    var ppX: Double = 0.0
    var ppY: Double = 0.0
    var ppThetaDeg: Double = 0.0
    var ppThetaRad: Double = 0.0
    var ppRobotPose = RobotPose(ppX, ppY, ppThetaRad)

    var currentDeg = 0.0
    var cameraX: Double = 0.0

    var cameraY: Double = 0.0
    var targetHive: RobotPose = poseSet.RIGHT_HIVE_AT


    var velXM: Double = 0.0
    var velYM: Double = 0.0

    var velXInch: Double = 0.0
    var velYInch: Double = 0.0
    var velInch: Double = 0.0

    var angVelRad: Double = 0.0

    val aprilTag = AprilTagProcessor.easyCreateWithDefaults()
//    val visionPortal = VisionPortal.easyCreateWithDefaults(hw.webcam1, aprilTag)
    val visionPortal = VisionPortal.Builder()
        .setCamera(hw.webcam1)
        .setCameraResolution(Size(800, 600))
        .setStreamFormat(VisionPortal.StreamFormat.YUY2)
        .addProcessor(aprilTag)
        .build()
    lateinit var currentDetections: MutableList<AprilTagDetection>


    var rightHive = true

    var isNotEmpty = true
    var onlySeesOtherColor = false


    fun init(ppStartPose: RobotPose){ //DO NOT CALL IN TELEOP
//        hw.pinpoint.resetPosAndIMU()
        hw.pinpoint.position = ppStartPose.asPose2D
        val ppPose = hw.pinpoint.position
        ppX = ppPose.getX(DistanceUnit.INCH)
        ppY = ppPose.getY(DistanceUnit.INCH)
        ppThetaRad = ppPose.getHeading(AngleUnit.RADIANS)
        ppThetaDeg = ppPose.getHeading(AngleUnit.DEGREES)
        ppRobotPose = RobotPose(ppX, ppY, ppThetaRad)
        cameraX = ppX
        cameraY = ppY

        hw.pollenTurretEncoder.reset()
    }

    fun update() {
        currentDeg = hw.pollenTurretEncoder.getCurrentPosition() / TICKS_PER_DEGREE
        Log.i("turret", currentDeg.toString())
        if(rightHive){
            targetHive = poseSet.RIGHT_HIVE_AT
        }else{
            targetHive = poseSet.LEFT_HIVE_AT
        }

        if (!isAuto) {
//            visionPortal.close()
//            visionPortal.stopStreaming()
        }

        hw.pinpoint.update()

        val ppPose = hw.pinpoint.position
        ppX = ppPose.getX(DistanceUnit.INCH)
        ppY = ppPose.getY(DistanceUnit.INCH)
        ppThetaRad = ppPose.getHeading(AngleUnit.RADIANS)
        ppThetaDeg = ppPose.getHeading(AngleUnit.DEGREES)
        ppRobotPose = RobotPose(ppX, ppY, ppThetaRad)

        velXM = hw.pinpoint.getVelX(DistanceUnit.METER)
        velYM = hw.pinpoint.getVelY(DistanceUnit.METER)

        velXInch = hw.pinpoint.getVelX(DistanceUnit.INCH)
        velYInch = hw.pinpoint.getVelY(DistanceUnit.INCH)
        velInch = hypot(velXInch, velYInch)

        angVelRad = hw.pinpoint.getHeadingVelocity(UnnormalizedAngleUnit.RADIANS)

        currentDetections = aprilTag.getDetections()

        for(detection in currentDetections){
            if(detection is AprilTagSingleDetection){
                continue
            }else if(detection is AprilTagClusterDetection){
                val cluster = detection;
                val clusterName = cluster.metadata.name;
                if(isRed){
                    if(clusterName.lowercase().contains("blue")) continue
                    if(rightHive && clusterName.lowercase().contains("scoring")) continue
                    if(!rightHive && clusterName.lowercase().contains("audience")) continue
                }else{
                    if(clusterName.lowercase().contains("red")) continue
                    if(!rightHive && clusterName.lowercase().contains("scoring")) continue
                    if(rightHive && clusterName.lowercase().contains("audience")) continue
                }
                if(cluster.metadata != null && cluster.ftcPose != null){
                    val bearing = -(cluster.ftcPose.bearing * (PI/180))
                    val range = cluster.ftcPose.range
                    Log.i("bearing", bearing.toString())
                    var y = cluster.ftcPose.y
//                    y = y * cos(bearing)
                    val z = cluster.ftcPose.z
                    val A = atan2(z,y)
                    val B = cameraAngle + A
//                    val H = hypot(z,y)
//                    var f = cos(B) * H
//                    val s = -(cluster.ftcPose.x * f/ cluster.ftcPose.y)

                    val groundRange = range * cos(B)
                    val strafe = groundRange * sin(bearing)
                    val forward = groundRange * cos(bearing)

                    Log.i("groundRange", groundRange.toString())
                    Log.i("Range", range.toString())
                    Log.i("forward", forward.toString())
                    Log.i("strafe", strafe.toString())
                    Log.i("cameraA", A.toString())
                    Log.i("cameraZ", z.toString())



//                    Log.i("apriltagF", f.toString())
//                    Log.i("apriltagX", s.toString())
                    val alpha = ppThetaRad + PI + (currentDeg * (PI/180))

                    Log.i("alpha", alpha.toString())

                    val xCamHive = abs(forward * cos(alpha) - strafe * sin(alpha))

                    val yCamHive = forward * sin(alpha) + strafe * cos(alpha)

                    Log.i("xCamHive", xCamHive.toString())
                    Log.i("yCamHive", yCamHive.toString())

                    if(isRed){
                        if(rightHive){
                            cameraX = poseSet.RIGHT_HIVE_AT.x - xCamHive
                            cameraY = poseSet.RIGHT_HIVE_AT.y - yCamHive
                        }else{
                            cameraX = poseSet.LEFT_HIVE_AT.x + xCamHive
                            cameraY = poseSet.LEFT_HIVE_AT.y + yCamHive
                        }
                    }else{
                        if(rightHive){
                            cameraX = poseSet.RIGHT_HIVE_AT.x + xCamHive
                            cameraY = poseSet.RIGHT_HIVE_AT.y + yCamHive
                        }else{
                            cameraX = poseSet.LEFT_HIVE_AT.x - xCamHive
                            cameraY = poseSet.LEFT_HIVE_AT.y - yCamHive
                        }
                    }

                }
            }
        }

        Log.i("detections", currentDetections.toString())
        isNotEmpty = currentDetections.isNotEmpty()


        if (isNotEmpty && (abs(ppRobotPose.x) > 36 || abs(ppRobotPose.y) > 24) &&liveUpdate) {
            var count = 0
            for (detection in currentDetections) {
                if (detection is AprilTagClusterDetection && detection.ftcPose != null) {

                    val clusterDet = detection

                    val roll = clusterDet.ftcPose.roll
                    var pitch = clusterDet.ftcPose.pitch

                    val clusterName = clusterDet.metadata.name
                    Log.i("name", clusterName)

                    val inverted = abs(roll) > 90
                    if (inverted) {
                        pitch = -pitch
                    }


                    //pitch<0 means that cluster is up
                    //pitch<0 means that cluster is down

                    if (isRed) {
                        if (clusterName.lowercase().contains("blue")) {
                            continue
                        }
                    }
                    if (!isRed) {
                        if (clusterName.lowercase().contains("red")) {
                            continue
                        }
                    }

                    count++
                    if (clusterName.lowercase().contains("audience")) {
                        if (abs(roll) > 90 && isRed) {
                            Log.i("hive", "a")
                            rightHive = false
                        } else if (abs(roll) > 90 && !isRed) {
                            Log.i("hive", "b")
                            rightHive = true
                        }
                        else if (abs(roll) < 90 && isRed){
                            Log.i("hive", "c")
                            rightHive = true
                        } else if (pitch < 90 && !isRed){
                            Log.i("hive", "d")
                            rightHive = false
                        }
                    } else if (clusterName.lowercase().contains("scoring")) {
                        if (abs(roll) > 90 && isRed) {
                            Log.i("hive", "e")
                            rightHive = true
                        } else if (abs(roll) > 90 && !isRed) {
                            Log.i("hive", "f")
                            rightHive = false
                        } else if (abs(roll) < 90 && isRed){
                            Log.i("hive", "g")
                            rightHive = false
                        } else if (pitch < 90 && !isRed){
                            Log.i("hive", "h")
                            rightHive = true
                        }
                        }
                    }
                }
                if (count > 0) {
                    onlySeesOtherColor = false
                } else {
                    onlySeesOtherColor = true
                }

            }


        }

    }